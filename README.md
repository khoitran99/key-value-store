# Key-Value Store

A distributed key-value store — monorepo containing the backend cluster, an admin dashboard frontend, and AWS infrastructure as code.

---

## Repository Layout

```
key-value-store/
├── backend/                    # Python / FastAPI — KV store nodes
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── src/
│   │   ├── config.py           # Config dataclass loaded from env vars
│   │   ├── main.py             # FastAPI app factory + lifespan
│   │   ├── api/
│   │   │   ├── admin.py        # GET /admin/status (+ ring, hints — Phase 9)
│   │   │   ├── client.py       # GET/PUT /key/{key} — Phase 9
│   │   │   └── internal.py     # /internal/* — Phases 5–8
│   │   ├── coordinator/        # Request routing — Phase 9
│   │   ├── ring/               # Consistent hash ring — Phase 2
│   │   ├── replication/        # Quorum fan-out + hinted handoff — Phases 6–7
│   │   ├── consistency/        # Vector clocks + LWW resolver — Phase 4
│   │   ├── gossip/             # Membership list + failure detection — Phase 5
│   │   ├── storage/            # Commit log, cache, bloom filter, SSTable — Phase 3
│   │   └── anti_entropy/       # Merkle tree + periodic sync — Phase 8
│   └── tests/
│       ├── unit/               # Per-module unit tests
│       └── integration/        # Docker Compose cluster tests — Phase 10
│
├── frontend/                   # Next.js 14 — cluster admin dashboard
│   ├── Dockerfile
│   ├── package.json
│   ├── next.config.ts
│   └── src/
│       ├── app/
│       │   ├── page.tsx        # Dashboard home
│       │   ├── ring/           # Hash ring visualizer — Phase 11
│       │   ├── membership/     # Gossip / node status — Phase 11
│       │   └── hints/          # Pending hinted handoffs — Phase 11
│       ├── components/         # Shared UI components — Phase 11
│       └── lib/
│           └── api.ts          # Typed fetch wrapper for /admin API
│
├── infra/                      # Terraform — AWS infrastructure
│   ├── variables.tf
│   ├── outputs.tf
│   ├── modules/
│   │   ├── networking/         # VPC, subnets, security groups — Phase 13
│   │   ├── ecr/                # Container registries — Phase 13
│   │   ├── efs/                # Persistent node volumes — Phase 14
│   │   ├── ecs/                # ECS Fargate cluster + services — Phase 15
│   │   ├── alb/                # Application Load Balancer — Phase 15
│   │   ├── frontend/           # CloudFront + ECS for dashboard — Phase 16
│   │   └── observability/      # CloudWatch logs + alarms — Phase 17
│   └── environments/
│       ├── dev/
│       └── prod/
│
├── docker-compose.yml          # 5-node local cluster + frontend
├── Makefile                    # Root orchestration targets
└── .gitignore
```

---

## Quick Start

**Prerequisites:** Docker, Docker Compose, Python 3.11+, Node 20+

```bash
# Start the full local cluster (5 KV nodes + admin dashboard)
make dev

# Backend nodes:  http://localhost:8001 … http://localhost:8005
# Admin dashboard: http://localhost:3000

# Stop the cluster (data volumes preserved)
make dev-down

# Stop and wipe all node data volumes
make dev-clean
```

**Run backend tests:**

```bash
make test-backend
# or directly:
cd backend && pip install -e ".[dev]" && python -m pytest tests/ -v
```

**Verify a node is healthy:**

```bash
curl http://localhost:8001/admin/status
```

---

## Characteristics

| Property | Requirement |
|---|---|
| Key-value pair size | < 10 KB |
| Data volume | Big data scale |
| Availability | High — responds even during failures |
| Scalability | Horizontal — supports large datasets |
| Scaling mode | Automatic (ECS Fargate — infrastructure phase) |
| Consistency | Tunable via quorum parameters (N, W, R) |
| Latency | Low |

**Default quorum:** N=3 replicas, W=2 write acks, R=2 read responses.

---

## System Architecture

```
Client
  │
  ▼
Any Node (coordinator role)
  │   hash(key) → walk ring clockwise → N replica nodes
  ▼
Consistent Hash Ring  (50 virtual node positions across 5 physical nodes)
  ├── node1  ├── node2  ├── node3  ├── node4  └── node5
```

Every node has the same responsibilities — there is no dedicated coordinator. Any node that receives a client request acts as coordinator for that request.

### Route Prefixes (per node, single port 8000)

| Prefix | Consumers | Purpose |
|---|---|---|
| `/key` | Clients | `GET`/`PUT`/`DELETE` key-value operations |
| `/admin` | Dashboard, operators | Cluster status, ring state, pending hints |
| `/internal` | Other nodes | Gossip, replication, handoff, Merkle sync |

---

## Core Components

### 1. Data Partition — Consistent Hashing (Phase 2)

Each physical node occupies `VNODE_COUNT` (default 10) positions on a SHA-256 hash ring. A key maps to the first N distinct physical nodes encountered clockwise from its position. Adding or removing a node remaps only ~1/N of keys.

### 2. Data Replication (Phase 6)

Writes fan out asynchronously to N replica nodes. A write is acknowledged to the client after W replicas confirm. Replication uses the `/internal/replicate` endpoint between nodes.

### 3. Consistency — Quorum Consensus

| Parameter | Meaning | Default |
|---|---|---|
| **N** | Number of replicas | 3 |
| **W** | Write quorum | 2 |
| **R** | Read quorum | 2 |

`W + R > N` (2+2 > 3) guarantees strong consistency — read and write sets always overlap.

| Goal | Configuration |
|---|---|
| Strong consistency | W + R > N |
| Fast writes | W=1, R=N |
| Fast reads | W=N, R=1 |
| High availability | W + R ≤ N (eventual) |

### 4. Inconsistency Resolution — Vector Clocks (Phase 4)

Each key carries a vector clock `[(node_id, version)]` tracking causality. Concurrent writes are resolved by **last-write-wins** using wall-clock timestamp.

### 5. Failure Detection — Gossip Protocol (Phase 5)

Each node maintains a membership list with heartbeat counters. Every `HEARTBEAT_INTERVAL_S` seconds, a node increments its own counter and pushes its list to 3 random peers. A node whose counter has not changed in `FAILURE_TIMEOUT_S` seconds is marked `SUSPECTED`, then `DEAD`.

### 6. Temporary Failures — Sloppy Quorum + Hinted Handoff (Phase 7)

When a target replica is `SUSPECTED`/`DEAD`, the system selects the next healthy node on the ring as a substitute. The substitute stores the data **plus a hint file** recording the intended target. When the target recovers, the substitute delivers all pending hints and deletes them.

Hint files live at: `{DATA_DIR}/hints/{target_node_id}/{uuid}.json`

### 7. Permanent Failures — Anti-Entropy + Merkle Trees (Phase 8)

A background task compares Merkle root hashes with each replica peer. When roots differ, the task traverses the tree to find diverged key ranges and syncs only those ranges — `O(log n)` data transferred vs `O(n)` for a full scan.

---

## Write Path

```
Client PUT
  │
  ▼
1. Append to commit log          (durability — survives crashes)
  │
  ▼
2. Write to in-memory cache
  │
  ▼
3. [Cache ≥ 80% full]
   Sort entries → flush to SSTable on disk
   Build bloom filter alongside SSTable
```

## Read Path

```
Client GET
  │
  ▼
1. Check in-memory cache         → HIT: return value
  │ MISS
  ▼
2. Check bloom filter per SSTable → filters out SSTables that cannot contain the key
  │
  ▼
3. Binary search candidate SSTables (newest first)
  │
  ▼
4. Return value to client
```

---

## Storage Engine

| Component | Format | Location |
|---|---|---|
| Commit log | Append-only JSON lines | `{DATA_DIR}/commit.log` |
| In-memory cache | Python dict | RAM |
| SSTable | Sorted JSON lines | `{DATA_DIR}/sstables/*.sst` |
| Bloom filter | Bit array (binary) | `{DATA_DIR}/sstables/*.bloom` |
| Hint files | JSON | `{DATA_DIR}/hints/{target}/{uuid}.json` |

---

## Configuration

All parameters are set via environment variables. Defaults shown.

| Variable | Default | Description |
|---|---|---|
| `NODE_ID` | *(required)* | Unique node identifier |
| `NODE_HOST` | `localhost` | Hostname used for inter-node addressing |
| `NODE_PORT` | `8000` | Port the node listens on |
| `SEED_NODES` | `""` | Comma-separated `host:port` of other nodes |
| `N` | `3` | Replica count |
| `W` | `2` | Write quorum |
| `R` | `2` | Read quorum |
| `VNODE_COUNT` | `10` | Virtual nodes per physical node |
| `CACHE_FLUSH_THRESHOLD` | `0.80` | Flush to SSTable when cache is this full |
| `HEARTBEAT_INTERVAL_S` | `1.0` | Gossip frequency (seconds) |
| `FAILURE_TIMEOUT_S` | `10.0` | Seconds without heartbeat → SUSPECTED |
| `DATA_DIR` | `/data` | Root directory for all on-disk data |

---

## Implementation Status

| Phase | Description | Status |
|---|---|---|
| **1** | Monorepo scaffold — directory layout, config, API stubs, Docker Compose | ✅ Done |
| **2** | Consistent hash ring with virtual nodes | ⬜ Pending |
| **3** | Storage engine — commit log, cache, SSTable, bloom filter | ⬜ Pending |
| **4** | Vector clocks + LWW conflict resolution | ⬜ Pending |
| **5** | Gossip protocol + failure detection | ⬜ Pending |
| **6** | Quorum replication + sloppy quorum + read repair | ⬜ Pending |
| **7** | Hinted handoff (on-disk hints + delivery on recovery) | ⬜ Pending |
| **8** | Anti-entropy — Merkle tree comparison + range sync | ⬜ Pending |
| **9** | Full API layer — client, admin, internal routes wired | ⬜ Pending |
| **10** | Backend integration tests (Docker Compose cluster) | ⬜ Pending |
| **11** | Frontend admin dashboard (ring, membership, hints views) | ⬜ Pending |
| **12** | Full local smoke test — all scenarios green | ⬜ Pending |
| **13** | AWS foundation — VPC, ECR, IAM (Terraform) | ⬜ Pending |
| **14** | EFS persistent storage for KV nodes | ⬜ Pending |
| **15** | ECS Fargate cluster — 5 nodes + ALB + Cloud Map | ⬜ Pending |
| **16** | Frontend on AWS — ECS + CloudFront + Route 53 | ⬜ Pending |
| **17** | Observability — CloudWatch logs, dashboards, alarms | ⬜ Pending |

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, uvicorn, httpx |
| Frontend | Next.js 14, React 18, TypeScript |
| Local cluster | Docker, Docker Compose |
| Infrastructure | AWS (ECS Fargate, EFS, ALB, CloudFront, Route 53) |
| IaC | Terraform |

---

## References

- [Amazon Dynamo Paper](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf)
- [Apache Cassandra](https://cassandra.apache.org/)
- System Design Interview – An Insider's Guide (Chapter: Design a Key-Value Store)
