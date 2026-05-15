# Key-Value Store

A distributed key-value store designed for high availability, scalability, and low latency — serving as the storage backbone for a URL Shortener system.

---

## Characteristics

| Property | Requirement |
|---|---|
| Key-value pair size | < 10 KB |
| Data volume | Big data scale |
| Availability | High — responds even during failures |
| Scalability | Horizontal — supports large datasets |
| Scaling mode | Automatic — servers added/removed based on traffic |
| Consistency | Tunable via quorum parameters (N, W, R) |
| Latency | Low |

---

## System Architecture

The system is **fully decentralized** — every node has the same set of responsibilities and there is no single point of failure.

```
Client
  │
  ▼
Coordinator Node  ←── acts as proxy between client and ring
  │
  ▼
Hash Ring (Consistent Hashing)
  ├── Node A
  ├── Node B
  ├── Node C
  └── Node N ...
```

**Key architectural properties:**
- Clients interact via two simple APIs: `get(key)` and `put(key, value)`.
- A **coordinator** node acts as a proxy, routing requests to the correct nodes.
- All nodes are distributed on a ring using **consistent hashing**.
- Adding or removing nodes is automatic and transparent.
- Data is replicated across multiple nodes for fault tolerance.

---

## Core Components

### 1. Data Partition — Consistent Hashing

Keys are mapped to positions on a hash ring. Nodes are also placed on the ring. A key is owned by the first node encountered when walking clockwise from the key's position on the ring.

Consistent hashing ensures that when nodes are added or removed, only a minimal fraction of keys need to be remapped.

### 2. Data Replication

After a key is mapped to a position on the hash ring, the system walks **clockwise** and selects the **first N servers** to store replicas. N is a configurable parameter.

```
Example (N = 3): key0 → replicated on s1, s2, s3
```

Replication is **asynchronous** to minimize write latency.

### 3. Consistency — Quorum Consensus

Three tunable parameters control the consistency/availability trade-off:

| Parameter | Meaning |
|---|---|
| **N** | Number of replicas |
| **W** | Write quorum — write succeeds when W replicas acknowledge |
| **R** | Read quorum — read succeeds when R replicas respond |

**Trade-off configurations:**

| Configuration | Effect |
|---|---|
| W + R > N | Strong consistency — overlapping read/write sets |
| W = 1, R = N | Fast writes, slow reads |
| W = N, R = 1 | Slow writes, fast reads |
| W + R ≤ N | Eventual consistency, high availability |

### 4. Inconsistency Resolution — Vector Clocks

A **vector clock** is a `[server, version]` pair associated with a data item. It tracks causality between versions so the system can determine whether one version:
- **precedes** another (safe to discard the older one)
- **succeeds** another (safe to discard the older one)
- **conflicts** with another (requires reconciliation)

This allows the system to detect and resolve write conflicts that arise from concurrent updates across replicas.

### 5. Failure Detection — Gossip Protocol

Each node maintains a **membership list** containing member IDs and heartbeat counters. The gossip protocol works as follows:

1. Each node periodically increments its own heartbeat counter.
2. Each node periodically sends its membership list to a set of **random** nodes.
3. Receiving nodes merge the incoming list with their own, propagating updates further.
4. A node is considered **potentially failed** if its heartbeat counter has not incremented for a configured time threshold.

This decentralized approach avoids a single point of failure in failure detection.

### 6. Handling Temporary Failures — Sloppy Quorum + Hinted Handoff

**Sloppy quorum:** Rather than strictly enforcing W/R quorum on the designated replica nodes, the system selects the **first W healthy servers** for writes and **first R healthy servers** for reads, skipping offline nodes.

**Hinted handoff:** When a target replica node is unavailable, a substitute node temporarily handles the request and stores the data with a "hint" indicating which node it belongs to. When the original node recovers, the substitute pushes the data back.

```
Example: s2 is down → s3 handles reads/writes for s2's data
         s2 recovers → s3 hands data back to s2
```

### 7. Handling Permanent Failures — Anti-Entropy + Merkle Trees

For replicas that are permanently lost, an **anti-entropy protocol** keeps replicas in sync by comparing data across nodes and propagating the newest version.

To minimize the data transferred during this comparison, a **Merkle tree** is used:
- Each leaf node is a hash of a data block.
- Each parent node is a hash of its children.
- Two replicas can identify divergences by comparing root hashes and traversing only differing subtrees — the comparison is `O(log n)` rather than `O(n)`.

---

## Write Path

```
Client PUT request
  │
  ▼
1. Append to commit log (durability)
  │
  ▼
2. Write to in-memory cache (fast access)
  │
  ▼
3. [When cache full / threshold reached]
   Flush to SSTable on disk (sorted-string table: sorted <key, value> pairs)
```

The commit log ensures durability — if the node crashes before flushing to disk, the write can be replayed on recovery.

## Read Path

```
Client GET request
  │
  ▼
1. Check in-memory cache
  ├── HIT  → return value
  └── MISS ↓
2. Check bloom filter
   (probabilistic filter — determines which SSTables *might* contain the key)
  │
  ▼
3. Query candidate SSTables on disk
  │
  ▼
4. Return result to client
```

The bloom filter avoids unnecessary disk reads for keys that do not exist in a given SSTable.

---

## Configuration Parameters

| Parameter | Description | Example |
|---|---|---|
| N | Number of replicas | 3 |
| W | Write quorum | 2 |
| R | Read quorum | 2 |
| Heartbeat interval | Gossip frequency | 1s |
| Heartbeat timeout | Node failure threshold | 10s |
| Cache threshold | % of cache capacity before SSTable flush | 80% |

---

## Project Structure (Planned)

```
key-value-store/
├── README.md
├── AGENT.md
├── src/
│   ├── coordinator/       # Request routing and proxy logic
│   ├── ring/              # Consistent hashing ring
│   ├── replication/       # Async replication, hinted handoff
│   ├── consistency/       # Quorum logic, vector clocks
│   ├── gossip/            # Gossip-based failure detection
│   ├── storage/           # Commit log, memory cache, SSTable, bloom filter
│   └── anti_entropy/      # Merkle tree, anti-entropy sync
└── tests/
```

---

## References

- [Amazon Dynamo Paper](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf)
- [Apache Cassandra](https://cassandra.apache.org/)
- System Design Interview – An Insider's Guide (Chapter: Design a Key-Value Store)
