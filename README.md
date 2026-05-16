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
│   │   ├── config.py           # Config dataclass from env vars
│   │   ├── main.py             # FastAPI app factory + lifespan (wires all services)
│   │   ├── api/
│   │   │   ├── admin.py        # GET /admin/status|ring|hints
│   │   │   ├── client.py       # GET/PUT/DELETE /key/{key}
│   │   │   └── internal.py     # /internal/gossip|replicate|read|merkle-root|sync-range
│   │   ├── coordinator/        # (routing logic lives in replicator.py)
│   │   ├── ring/
│   │   │   └── hash_ring.py    # Consistent hash ring with virtual nodes
│   │   ├── replication/
│   │   │   ├── replicator.py   # Async quorum write/read + sloppy quorum + read repair
│   │   │   └── hinted_handoff.py  # On-disk hints + async delivery on recovery
│   │   ├── consistency/
│   │   │   ├── vector_clock.py # VectorClock with increment/merge/compare
│   │   │   └── resolver.py     # Last-write-wins resolver
│   │   ├── gossip/
│   │   │   ├── membership.py   # MembershipList + NodeStatus (ALIVE/SUSPECTED/DEAD)
│   │   │   └── gossip_service.py  # Background gossip task + bootstrap
│   │   ├── storage/
│   │   │   ├── commit_log.py   # Append-only JSON-lines log
│   │   │   ├── mem_cache.py    # In-memory dict with threshold-based flush
│   │   │   ├── bloom_filter.py # Bit-array bloom filter (scratch, serialisable)
│   │   │   ├── sstable.py      # Sorted JSON-lines SSTable + paired bloom filter
│   │   │   └── engine.py       # Orchestrates write path + read path
│   │   └── anti_entropy/
│   │       ├── merkle_tree.py  # Binary Merkle tree from {key: hash} pairs
│   │       └── sync_service.py # Periodic background anti-entropy sync
│   └── tests/
│       ├── unit/               # 104 unit tests (all passing, no Docker needed)
│       └── integration/        # 12 cluster tests (auto-skip if Docker not running)
│
├── frontend/                   # Next.js 14 — cluster admin dashboard
│   ├── Dockerfile
│   ├── package.json
│   ├── next.config.ts
│   └── src/
│       ├── app/
│       │   ├── page.tsx            # Overview — 5-node status grid, polling every 3 s
│       │   ├── ring/page.tsx       # SVG hash ring visualiser + vnode breakdown
│       │   ├── membership/page.tsx # Live membership table (heartbeat, status, age)
│       │   └── hints/page.tsx      # Pending hinted handoff counts per target node
│       └── lib/
│           └── api.ts              # Typed fetch wrappers for /admin API
│
├── infra/                      # Terraform — AWS infrastructure (Phase 13–17)
│   ├── variables.tf
│   ├── outputs.tf
│   ├── modules/
│   │   ├── networking/         # VPC, subnets, security groups
│   │   ├── ecr/                # Container registries
│   │   ├── efs/                # Persistent EFS volumes for KV nodes
│   │   ├── ecs/                # ECS Fargate cluster + task defs + services
│   │   ├── alb/                # Application Load Balancer
│   │   ├── frontend/           # CloudFront + ECS for dashboard
│   │   └── observability/      # CloudWatch logs + alarms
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

**Prerequisites:** Docker, Docker Compose, Python 3.12+, Node 20+

```bash
# Start the full local cluster (5 KV nodes + admin dashboard)
make dev

# Verify cluster is healthy
make smoke-test

# Admin dashboard
open http://localhost:3000

# Backend nodes are at :8001–:8005
curl http://localhost:8001/admin/status
```

**Run all backend tests (unit + integration):**

```bash
make test-backend
# Unit tests always run.
# Integration tests auto-skip unless `make dev` is running.
```

**Stop the cluster:**

```bash
make dev-down       # stop containers, preserve data volumes
make dev-clean      # stop + wipe all data volumes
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
`W + R > N` (2+2 > 3) guarantees strong consistency.

---

## API Reference

### Client API

| Method | Path | Description |
|---|---|---|
| `PUT` | `/key/{key}` | Write a value. Body: `{"value": "..."}`. Returns `{ok, vector_clock}`. |
| `GET` | `/key/{key}` | Read a value. Returns `{key, value, vector_clock}` or 404. |
| `DELETE` | `/key/{key}` | Tombstone a key (value set to null). Returns `{ok, vector_clock}`. |

### Admin API

| Method | Path | Description |
|---|---|---|
| `GET` | `/admin/status` | Node health, N/W/R config, membership summary. |
| `GET` | `/admin/ring` | All ring positions and node assignments. |
| `GET` | `/admin/hints` | Pending hinted handoff file counts per target node. |

### Internal API (node-to-node)

| Method | Path | Description |
|---|---|---|
| `POST` | `/internal/gossip` | Receive membership list from peer. |
| `POST` | `/internal/replicate` | Store a replicated write locally. |
| `GET` | `/internal/read` | Read a key from local storage. |
| `GET` | `/internal/merkle-root` | Return local Merkle tree root hash. |
| `POST` | `/internal/sync-range` | Apply a batch of entries from anti-entropy sync. |

---

## System Architecture

```
Client
  │
  ▼
Any Node (coordinator role, all nodes equal)
  │   hash(key) → walk ring clockwise → N replica nodes
  ▼
Consistent Hash Ring  (50 virtual node positions across 5 physical nodes)
  ├── node1  ├── node2  ├── node3  ├── node4  └── node5
```

Every node has the same responsibilities. Any node that receives a client request becomes the coordinator for that request — there is no dedicated coordinator.

### Route Prefixes (per node, single port 8000)

| Prefix | Consumers | Purpose |
|---|---|---|
| `/key` | Clients | `GET`/`PUT`/`DELETE` key-value operations |
| `/admin` | Dashboard, operators | Cluster status, ring state, pending hints |
| `/internal` | Other nodes | Gossip, replication, handoff, Merkle sync |

---

## Core Components

### 1. Data Partition — Consistent Hashing

Each physical node occupies `VNODE_COUNT` (default 10) positions on a SHA-256 hash ring. A key maps to the first N distinct physical nodes encountered clockwise from its position. Adding or removing a node remaps only ~1/N of keys.

**File:** [`backend/src/ring/hash_ring.py`](backend/src/ring/hash_ring.py)

### 2. Data Replication (Quorum)

Writes fan out asynchronously to N replica nodes (or the next healthy substitute under sloppy quorum). A write succeeds when W nodes acknowledge. A read succeeds when R nodes respond; the winning version is resolved by the LWW resolver and stale replicas are repaired asynchronously.

**Files:** [`replication/replicator.py`](backend/src/replication/replicator.py)

| Parameter | Default | Effect |
|---|---|---|
| N | 3 | Replicas per key |
| W | 2 | Write acks required |
| R | 2 | Read responses required |

### 3. Consistency — Vector Clocks + LWW

Each key carries a `VectorClock` (`{node_id: version}`) tracking causality. When two versions are concurrent (neither dominates), the resolver picks the one with the higher wall-clock timestamp (last-write-wins).

**Files:** [`consistency/vector_clock.py`](backend/src/consistency/vector_clock.py), [`consistency/resolver.py`](backend/src/consistency/resolver.py)

### 4. Failure Detection — Gossip Protocol

Every `HEARTBEAT_INTERVAL_S` seconds each node increments its own counter and pushes its membership list to 3 random alive peers. A node is marked `SUSPECTED` if its counter hasn't changed in `FAILURE_TIMEOUT_S` seconds, then `DEAD` after twice that.

**Files:** [`gossip/membership.py`](backend/src/gossip/membership.py), [`gossip/gossip_service.py`](backend/src/gossip/gossip_service.py)

### 5. Temporary Failures — Sloppy Quorum + Hinted Handoff

When a target replica is `SUSPECTED`/`DEAD`, the next healthy node on the ring substitutes and stores a **hint file** at `{DATA_DIR}/hints/{target_node_id}/{uuid}.json`. When gossip detects the target has recovered, hint delivery is triggered automatically.

**File:** [`replication/hinted_handoff.py`](backend/src/replication/hinted_handoff.py)

### 6. Permanent Failures — Anti-Entropy + Merkle Tree

A background task (every 30 s) compares Merkle root hashes with each replica peer. On mismatch, it pushes all local entries to the diverged peer; the peer applies only entries newer than its local copy.

**Files:** [`anti_entropy/merkle_tree.py`](backend/src/anti_entropy/merkle_tree.py), [`anti_entropy/sync_service.py`](backend/src/anti_entropy/sync_service.py)

---

## Write Path

```
Client PUT
  │
  ▼
1. Vector clock increment on coordinator
  │
  ▼
2. Append to commit log          (durability — survives crashes)
  │
  ▼
3. Write to in-memory cache
  │
  ▼
4. [Cache ≥ 80% full]
   Sort entries → flush to SSTable on disk
   Build bloom filter alongside SSTable
  │
  ▼
5. Fan-out to W replicas (async httpx), await W acks
```

## Read Path

```
Client GET
  │
  ▼
1. Fan-out read to R replicas
  │
  ├── Local: cache → bloom filter → SSTable (newest first)
  └── Remote: GET /internal/read
  │
  ▼
2. Collect R responses → resolve (causal or LWW)
  │
  ▼
3. Async read repair → push winner to stale replicas
  │
  ▼
4. Return value to client
```

---

## Storage Engine

| Component | Format | Location |
|---|---|---|
| Commit log | Append-only JSON lines | `{DATA_DIR}/commit.log` |
| In-memory cache | Python dict | RAM (flush at 80% of max_items) |
| SSTable | Sorted JSON lines | `{DATA_DIR}/sstables/{timestamp}.sst` |
| Bloom filter | Binary (m + k header + bit array) | `{DATA_DIR}/sstables/{timestamp}.bloom` |
| Hint files | JSON | `{DATA_DIR}/hints/{target}/{uuid}.json` |

**File:** [`storage/engine.py`](backend/src/storage/engine.py)

---

## Configuration

All parameters are set via environment variables (defaults shown).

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
| **2** | Consistent hash ring with virtual nodes | ✅ Done |
| **3** | Storage engine — commit log, cache, SSTable, bloom filter | ✅ Done |
| **4** | Vector clocks + LWW conflict resolution | ✅ Done |
| **5** | Gossip protocol + failure detection | ✅ Done |
| **6** | Quorum replication + sloppy quorum + read repair | ✅ Done |
| **7** | Hinted handoff (on-disk hints + delivery on recovery) | ✅ Done |
| **8** | Anti-entropy — Merkle tree comparison + sync | ✅ Done |
| **9** | Full API layer — client, admin, internal routes wired | ✅ Done |
| **10** | Backend unit tests (104 passing) + integration test suite | ✅ Done |
| **11** | Frontend admin dashboard (overview, ring, membership, hints) | ✅ Done |
| **12** | `make smoke-test` target wired | ✅ Done |
| **13** | AWS foundation — VPC, ECR, IAM (Terraform) | ⬜ Pending |
| **14** | EFS persistent storage for KV nodes | ⬜ Pending |
| **15** | ECS Fargate cluster — 5 nodes + ALB + Cloud Map | ⬜ Pending |
| **16** | Frontend on AWS — ECS + CloudFront + Route 53 | ⬜ Pending |
| **17** | Observability — CloudWatch logs, dashboards, alarms | ⬜ Pending |

**Test summary (no Docker required):**  
`104 unit tests passing · 12 integration tests auto-skip without cluster`

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, uvicorn, httpx |
| Frontend | Next.js 14, React 18, TypeScript |
| Local cluster | Docker, Docker Compose |
| Infrastructure | AWS (ECS Fargate, EFS, ALB, CloudFront, Route 53) |
| IaC | Terraform |

---

## References

- [Amazon Dynamo Paper](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf)
- [Apache Cassandra](https://cassandra.apache.org/)
- System Design Interview – An Insider's Guide (Chapter: Design a Key-Value Store)
