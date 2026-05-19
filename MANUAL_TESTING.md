# Manual Testing Guide — Distributed Key-Value Store

This guide walks through every testable behaviour of the system using `curl` commands against the live Docker Compose cluster. Tests are ordered from simplest to most complex. Each section states what to run, what to expect, and what behaviour it verifies.

---

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Starting the Cluster](#2-starting-the-cluster)
3. [Cluster Health Check](#3-cluster-health-check)
4. [Client API — Basic CRUD](#4-client-api--basic-crud)
5. [Admin API](#5-admin-api)
6. [Distributed Behaviour](#6-distributed-behaviour)
7. [Gossip and Membership](#7-gossip-and-membership)
8. [Node Failure — Sloppy Quorum and Hinted Handoff](#8-node-failure--sloppy-quorum-and-hinted-handoff)
9. [Node Recovery — Hint Delivery](#9-node-recovery--hint-delivery)
10. [Anti-Entropy — Merkle Tree Sync](#10-anti-entropy--merkle-tree-sync)
11. [Internal API](#11-internal-api)
12. [Frontend Dashboard](#12-frontend-dashboard)
13. [Quorum Configuration](#13-quorum-configuration)
14. [Cleanup](#14-cleanup)
15. [Troubleshooting](#15-troubleshooting)

---

## 1. Prerequisites

| Tool                    | Purpose                     | Install                                           |
| ----------------------- | --------------------------- | ------------------------------------------------- |
| Docker + Docker Compose | Run the cluster             | [docker.com](https://docs.docker.com/get-docker/) |
| `curl`                  | Send HTTP requests          | pre-installed on macOS/Linux                      |
| `jq`                    | Pretty-print JSON responses | `brew install jq` / `apt install jq`              |
| Web browser             | Dashboard (Phase 11)        | any                                               |

Verify tools are available:

```bash
docker --version
docker compose version
curl --version
jq --version
```

**Node addresses used throughout this guide:**

| Node     | URL                   |
| -------- | --------------------- |
| node1    | http://localhost:8001 |
| node2    | http://localhost:8002 |
| node3    | http://localhost:8003 |
| node4    | http://localhost:8004 |
| node5    | http://localhost:8005 |
| Frontend | http://localhost:3000 |

---

## 2. Starting the Cluster

```bash
# Build images and start all 6 containers (5 KV nodes + frontend)
make dev
```

Wait ~10 seconds for all nodes to start and gossip to bootstrap, then run:

```bash
make smoke-test
```

**Expected output:**

```
==> Checking all 5 nodes healthy...
  node on port 8001: OK
  node on port 8002: OK
  node on port 8003: OK
  node on port 8004: OK
  node on port 8005: OK
==> Writing test key via node1...
==> Reading back via node3...
  read-your-own-write: OK
==> Smoke test PASSED
```

If the smoke test fails, see [§15 Troubleshooting](#15-troubleshooting).

---

## 3. Cluster Health Check

### 3.1 Check all nodes individually

```bash
for port in 8001 8002 8003 8004 8005; do
  echo -n "node on :$port → "
  curl -s http://localhost:$port/admin/status | jq -r '.node_id + " (" + .status + ")"'
done
```

**Expected:** Each line shows `nodeX (ok)`.

---

### 3.2 Inspect a single node's full status

```bash
curl -s http://localhost:8001/admin/status | jq
```

**Expected response:**

```json
{
  "node_id": "node1",
  "host": "node1",
  "port": 8000,
  "status": "ok",
  "config": {
    "n": 3,
    "w": 2,
    "r": 2,
    "vnode_count": 10,
    "seed_nodes": ["node2:8000", "node3:8000", "node4:8000", "node5:8000"]
  },
  "membership": {
    "total": 5,
    "alive": 5,
    "suspected": 0,
    "dead": 0,
    "members": [ ... ]
  }
}
```

**Verifies:** Node is running, config loaded correctly, gossip has discovered all peers.

---

## 4. Client API — Basic CRUD

### 4.1 Write a key (PUT)

```bash
curl -s -X PUT http://localhost:8001/key/greeting \
  -H "Content-Type: application/json" \
  -d '{"value": "hello world"}' | jq
```

**Expected:**

```json
{
  "ok": true,
  "vector_clock": {
    "node1": 1
  }
}
```

**Verifies:** Write is accepted, vector clock initialised for this node.

---

### 4.2 Read a key (GET)

```bash
curl -s http://localhost:8001/key/greeting | jq
```

**Expected:**

```json
{
  "key": "greeting",
  "value": "hello world",
  "vector_clock": {
    "node1": 1
  }
}
```

**Verifies:** Read quorum (R=2) satisfied, value returned correctly.

---

### 4.3 Read a missing key

```bash
curl -s -o /dev/null -w "%{http_code}" http://localhost:8001/key/does-not-exist
```

**Expected:** `404`

**Verifies:** Missing key returns 404, not an error.

---

### 4.4 Overwrite a key — vector clock increments

```bash
# Second write
curl -s -X PUT http://localhost:8001/key/greeting \
  -H "Content-Type: application/json" \
  -d '{"value": "hello again"}' | jq
```

**Expected:** `vector_clock` shows `"node1": 2` (incremented).

```bash
# Confirm new value
curl -s http://localhost:8001/key/greeting | jq '.value'
```

**Expected:** `"hello again"`

**Verifies:** Vector clock increments on each write; latest value wins on read.

---

### 4.5 Delete a key (tombstone)

```bash
curl -s -X DELETE http://localhost:8001/key/greeting | jq
```

**Expected:**

```json
{
  "ok": true,
  "vector_clock": { "node1": 3 }
}
```

```bash
# Read tombstoned key
curl -s http://localhost:8001/key/greeting | jq
```

**Expected:** `404` or `{"value": null, ...}` — tombstone is propagated.

**Verifies:** Delete writes a null tombstone through the quorum.

---

### 4.6 Write multiple keys

```bash
for key in alpha beta gamma delta; do
  curl -s -X PUT http://localhost:8001/key/$key \
    -H "Content-Type: application/json" \
    -d "{\"value\": \"$key-value\"}" | jq -r '.ok'
done
```

**Expected:** Four lines of `true`.

**Verifies:** Multiple keys can be written in sequence.

---

## 5. Admin API

### 5.1 Ring state — inspect vnode distribution

```bash
curl -s http://localhost:8001/admin/ring | jq '{nodes, vnode_count}'
```

**Expected:**

```json
{
  "nodes": ["node1", "node2", "node3", "node4", "node5"],
  "vnode_count": 50
}
```

> `vnode_count` = 5 nodes × 10 vnodes each = 50 total positions on the ring.

```bash
# Count positions per node
curl -s http://localhost:8001/admin/ring | jq '[.positions | to_entries | group_by(.value) | .[] | {node: .[0].value, count: length}]'
```

**Verifies:** Virtual nodes are distributed across all physical nodes.

---

### 5.2 Pending hints — should be zero when cluster is healthy

```bash
curl -s http://localhost:8001/admin/hints | jq
```

**Expected:**

```json
{
  "pending": {},
  "total": 0
}
```

**Verifies:** No hinted handoffs pending — all replicas are reachable.

---

## 6. Distributed Behaviour

### 6.1 Write on one node, read from a different node

```bash
# Write via node2
curl -s -X PUT http://localhost:8002/key/cross-node \
  -H "Content-Type: application/json" \
  -d '{"value": "written-on-node2"}' | jq

# Brief pause for async replication to complete
sleep 0.5

# Read via node4
curl -s http://localhost:8004/key/cross-node | jq
```

**Expected:** Value `"written-on-node2"` returned from node4.

**Verifies:** Quorum write replicates to N=3 nodes; any node can read it with R=2.

---

### 6.2 Read-your-own-write guarantee (W+R > N)

With the default config (N=3, W=2, R=2), `W + R = 4 > 3 = N`, so write and read sets must overlap by at least one node. This guarantees the latest written value is always seen.

```bash
KEY="ryw-$(date +%s)"

# Write via node1
curl -s -X PUT http://localhost:8001/key/$KEY \
  -H "Content-Type: application/json" \
  -d '{"value": "guaranteed-visible"}' > /dev/null

# Read immediately from node5 (different node)
curl -s http://localhost:8005/key/$KEY | jq '.value'
```

**Expected:** `"guaranteed-visible"` (no sleep needed).

**Verifies:** Strong consistency guarantee holds under the default W+R>N config.

---

### 6.3 Observe vector clock causality across writes

```bash
KEY="causality-test"

curl -s -X PUT http://localhost:8001/key/$KEY \
  -H "Content-Type: application/json" \
  -d '{"value": "v1"}' | jq '.vector_clock'

curl -s -X PUT http://localhost:8002/key/$KEY \
  -H "Content-Type: application/json" \
  -d '{"value": "v2"}' | jq '.vector_clock'

curl -s -X PUT http://localhost:8003/key/$KEY \
  -H "Content-Type: application/json" \
  -d '{"value": "v3"}' | jq '.vector_clock'
```

**Expected:** Each write increments its coordinator node's version in the clock:

```json
{ "node1": 1 }         # after write 1
{ "node1": 1, "node2": 1 }  # after write 2 (merges existing clock)
{ "node1": 1, "node2": 1, "node3": 1 }  # after write 3
```

**Verifies:** Vector clocks correctly track causality across coordinators.

---

## 7. Gossip and Membership

### 7.1 Wait for gossip to converge (immediately after startup)

```bash
# Poll until all nodes know about all peers
for port in 8001 8002 8003 8004 8005; do
  echo -n "node :$port sees "
  curl -s http://localhost:$port/admin/status | jq -r '.membership | "\(.alive) alive, \(.suspected) suspected"'
done
```

**Expected:** Each node reports `5 alive, 0 suspected`.

> If you see `1 alive` or `2 alive` immediately after startup, wait 3–5 seconds for gossip to propagate and retry.

---

### 7.2 Inspect full membership list from one node

```bash
curl -s http://localhost:8001/admin/status | jq '.membership.members[] | {node_id, status, heartbeat}'
```

**Expected:** 5 entries, all `"status": "alive"`, heartbeat counters incrementing every second.

**Verifies:** Gossip has propagated membership; heartbeats are being exchanged.

---

### 7.3 Watch heartbeat counters increase in real time

```bash
# Run twice 3 seconds apart; heartbeat counters should be higher on the second run
curl -s http://localhost:8001/admin/status | jq '[.membership.members[] | {node_id, heartbeat}]'
sleep 3
curl -s http://localhost:8001/admin/status | jq '[.membership.members[] | {node_id, heartbeat}]'
```

**Expected:** All heartbeat values higher in the second run.

**Verifies:** Gossip background task is incrementing and propagating counters.

---

## 8. Node Failure — Sloppy Quorum and Hinted Handoff

This is the key distributed systems scenario. We stop one node, verify the cluster continues to serve requests using sloppy quorum, and confirm hints are written for the downed node.

### 8.1 Write a baseline key before the failure

```bash
curl -s -X PUT http://localhost:8001/key/pre-failure \
  -H "Content-Type: application/json" \
  -d '{"value": "written-before-failure"}' | jq
```

---

### 8.2 Stop node3

```bash
docker compose stop node3
```

Verify it is stopped:

```bash
curl -s -o /dev/null -w "%{http_code}" http://localhost:8003/admin/status
```

**Expected:** `000` (connection refused) or `curl` error.

---

### 8.3 Wait for gossip to mark node3 as SUSPECTED or DEAD

Gossip marks a node SUSPECTED after `FAILURE_TIMEOUT_S` (default 10 s), and DEAD after `FAILURE_TIMEOUT_S * 2` (default 20 s). Run this check immediately after stopping node3 — if steps 8.1 and 8.2 took more than 10 s, node3 may already be DEAD by the time you check.

```bash
sleep 15

curl -s http://localhost:8001/admin/status | jq '.membership.members[] | select(.node_id == "node3") | {node_id, status}'
```

**Expected:** `"suspected"` if checked within 20 s of stopping node3, or `"dead"` if more than 20 s have passed. Both are correct — SUSPECTED is a brief 10-second transition window before DEAD.

```json
{ "node_id": "node3", "status": "suspected" }
{ "node_id": "node3", "status": "dead" }
```

---

### 8.4 Write several keys while node3 is down (sloppy quorum in action)

Write multiple keys to increase the chance of hitting a key whose ring replicas include node3. With N=3 out of 5 nodes, each key has a ~60% chance of having node3 as a replica.

```bash
for key in during-failure alpha bravo charlie delta echo foxtrot golf; do
  curl -s -X PUT http://localhost:8001/key/$key \
    -H "Content-Type: application/json" \
    -d '{"value": "written-during-failure"}' > /dev/null
done
echo "writes done"
```

**Expected:** All writes return `"ok": true` — sloppy quorum finds W=2 healthy nodes for every key even with node3 down.

A hint is only written when node3 is one of the **intended ring replicas** for a given key but couldn't be reached. Not every key maps to node3, so writing multiple keys ensures at least one triggers a hint.

---

### 8.5 Verify hints are pending

```bash
# Check hints on all healthy nodes
for port in 8001 8002 8004 8005; do
  echo -n "node :$port hints → "
  curl -s http://localhost:$port/admin/hints | jq -r '.total'
done
```

**Expected:** One or more nodes shows a non-zero hint count. The hints are for `node3`.

```bash
# See which node holds hints for node3
for port in 8001 8002 8004 8005; do
  result=$(curl -s http://localhost:$port/admin/hints | jq -r '.pending | to_entries[] | select(.key | contains("node3")) | "\(.key): \(.value)"')
  if [ -n "$result" ]; then
    echo "node :$port → $result"
  fi
done
```

---

### 8.6 Confirm reads still work (R=2 from healthy nodes)

```bash
curl -s http://localhost:8001/key/during-failure | jq '.value'
```

**Expected:** `"written-during-failure"` — read quorum satisfied by 2 healthy nodes.

```bash
curl -s http://localhost:8002/key/pre-failure | jq '.value'
```

**Expected:** `"written-before-failure"` — older key still readable.

---

## 9. Node Recovery — Hint Delivery

### 9.1 Restart node3

```bash
docker compose start node3
```

Wait a few seconds for node3 to come back online and serve requests:

```bash
sleep 5
curl -s http://localhost:8003/admin/status | jq '.status'
```

**Expected:** `"ok"`

---

### 9.2 Wait for gossip to detect the recovery

Gossip runs every 1 second. Within a few cycles, the substitute nodes will detect node3 is ALIVE again and trigger hint delivery.

```bash
sleep 5

# Check that node3 is alive in the membership view
curl -s http://localhost:8001/admin/status | jq '.membership.members[] | select(.node_id == "node3") | {node_id, status}'
```

**Expected:** `"status": "alive"`

---

### 9.3 Confirm hints have been delivered

```bash
for port in 8001 8002 8004 8005; do
  echo -n "node :$port hints → "
  curl -s http://localhost:$port/admin/hints | jq -r '.total'
done
```

**Expected:** All nodes show `0` — hints were delivered and deleted.

---

### 9.4 Read a hinted key from node3 directly

Not every key maps to node3 as a ring replica. First find which of the written keys node3 is responsible for, then read one:

```bash
for key in during-failure alpha bravo charlie delta echo foxtrot golf; do
  result=$(curl -s "http://localhost:8003/internal/read?key=$key" | jq -r '.value // empty')
  if [ -n "$result" ]; then
    echo "node3 has '$key' = '$result'"
  fi
done
```

**Expected:** Three or more keys show up with value `"written-during-failure"` — these are the keys whose ring replicas include node3.

**Verifies:** End-to-end hinted handoff cycle: substitute stored hint → node recovered → hint delivered → data consistent.

---

## 10. Anti-Entropy — Merkle Tree Sync

### 10.1 Inspect Merkle root hashes on all nodes

After the cluster has been running and data has been written, all replica nodes for a given key range should have the same Merkle root hash.

```bash
for port in 8001 8002 8003 8004 8005; do
  echo -n "node :$port merkle root → "
  curl -s http://localhost:$port/internal/merkle-root | jq -r '.root_hash' | cut -c1-16
done
```

> Nodes that share the same data will have the same root hash. Nodes responsible for different key ranges will differ — this is expected.

---

### 10.2 Simulate divergence and observe sync

Inject a key directly into one node's local storage (bypassing quorum):

```bash
# Write a key only to node2, not through the cluster
curl -s -X POST http://localhost:8002/internal/replicate \
  -H "Content-Type: application/json" \
  -d '{"key": "orphan-key", "value": "only-on-node2", "vector_clock": {"node2": 99}}' | jq
```

Check that the key exists on node2 but not (initially) on its replica peers:

```bash
curl -s "http://localhost:8002/internal/read?key=orphan-key" | jq '.value'
curl -s "http://localhost:8001/internal/read?key=orphan-key" | jq '.value'
```

**Expected:** node2 returns `"only-on-node2"`, node1 returns `{}` (not found).

Wait for the anti-entropy background task to run (interval: 30 s):

```bash
sleep 35
curl -s http://localhost:8001/internal/read?key=orphan-key | jq '.value'
```

**Expected:** `"only-on-node2"` — anti-entropy synced it to node1.

**Verifies:** Merkle tree comparison detected divergence; sync pushed the missing entry.

---

### 10.3 Trigger sync-range manually (immediate)

You can also call the sync endpoint directly without waiting for the background task:

```bash
# Tell node1 to apply a specific entry
curl -s -X POST http://localhost:8001/internal/sync-range \
  -H "Content-Type: application/json" \
  -d '{
    "entries": [
      {"key": "manual-sync", "value": "synced-directly", "vector_clock": {"node3": 1}, "timestamp": 1700000000.0}
    ]
  }' | jq
```

**Expected:** `{"applied": 1}`

```bash
curl -s "http://localhost:8001/internal/read?key=manual-sync" | jq '.value'
```

**Expected:** `"synced-directly"`

---

## 11. Internal API

These endpoints are used by nodes to talk to each other. You can call them directly for debugging.

### 11.1 POST /internal/gossip — inject membership update

```bash
curl -s -X POST http://localhost:8001/internal/gossip \
  -H "Content-Type: application/json" \
  -d '{
    "members": [
      {
        "node_id": "node99",
        "host": "fake-host",
        "port": 9999,
        "heartbeat": 1,
        "updated_at": '"$(date +%s)"'.0,
        "status": "alive"
      }
    ]
  }' | jq
```

**Expected:** `{"ok": true}`

```bash
# Confirm node99 now appears in node1's membership list
curl -s http://localhost:8001/admin/status | jq '.membership.members[] | select(.node_id == "node99")'
```

**Expected:** The fake node appears. It will disappear after `FAILURE_TIMEOUT_S` (10 s) since its heartbeat will never increment.

---

### 11.2 POST /internal/replicate — direct local write

```bash
curl -s -X POST http://localhost:8004/internal/replicate \
  -H "Content-Type: application/json" \
  -d '{"key": "direct-write", "value": "bypassed-quorum", "vector_clock": {"node4": 5}}' | jq
```

**Expected:** `{"ok": true}`

```bash
curl -s "http://localhost:8004/internal/read?key=direct-write" | jq
```

**Expected:** Value, vector clock, and timestamp returned.

---

### 11.3 GET /internal/read — local storage read

```bash
curl -s "http://localhost:8001/internal/read?key=greeting" | jq
```

**Expected:** The value stored in node1's local storage (not a quorum read). Returns `{}` if the key is not present locally.

---

### 11.4 GET /internal/merkle-root

```bash
curl -s http://localhost:8001/internal/merkle-root | jq
```

**Expected:**

```json
{
  "root_hash": "a3f9...64 hex characters..."
}
```

---

## 12. Frontend Dashboard

Open [http://localhost:3000](http://localhost:3000) in a browser.

### 12.1 Overview page (`/`)

**What to check:**

- All 5 node cards are displayed.
- Each card shows `node_id`, `N / W / R`, `peers alive`, and `suspected` count.
- All cards show `ok` in the top-right corner (green).
- The header shows `5/5 nodes healthy`.
- Cards update automatically every 3 seconds — watch the page without refreshing.

**Action:** Stop a node and watch a card turn red:

```bash
docker compose stop node2
```

After ~3 s the page updates. After 12 s (gossip timeout), the `suspected` counter on remaining nodes increments.

Restart:

```bash
docker compose start node2
sleep 5
```

The card should return to `ok`.

---

### 12.2 Ring visualizer (`/ring`)

Navigate to [http://localhost:3000/ring](http://localhost:3000/ring).

**What to check:**

- SVG ring diagram renders with coloured dots for each node's virtual node positions.
- Each colour corresponds to a physical node shown in the legend.
- Dots are distributed around the full circle (360°).
- The legend shows `(10 vnodes)` per physical node.

> The ring is a static snapshot — it does not poll. Refresh the page to update.

---

### 12.3 Membership page (`/membership`)

Navigate to [http://localhost:3000/membership](http://localhost:3000/membership).

**What to check:**

- Table shows 5 rows, one per node.
- `Status` column shows `ALIVE` in green for all nodes.
- `Heartbeat` column increments every second.
- `Last Seen (s ago)` stays near `0–2` for alive nodes.
- The table refreshes every 2 seconds automatically.

**Action — simulate a failure:**

```bash
docker compose stop node4
```

After 10–12 s the `Status` for node4 turns `SUSPECTED` (yellow). After another 10 s it turns `DEAD` (red).

```bash
docker compose start node4
```

After 3–5 s, `node4` returns to `ALIVE`.

---

### 12.4 Hints page (`/hints`)

Navigate to [http://localhost:3000/hints](http://localhost:3000/hints).

**What to check (healthy cluster):**

- "Total pending hints: **0**" in green.
- "No pending hints — all replicas are in sync." message.

**Action — generate hints:**

```bash
docker compose stop node5
sleep 12

# Write keys that may be intended for node5
for i in $(seq 1 10); do
  curl -s -X PUT http://localhost:8001/key/hint-test-$i \
    -H "Content-Type: application/json" \
    -d "{\"value\": \"$i\"}" > /dev/null
done
```

Refresh the hints page. A row should appear for `node5` with a count of pending hints.

```bash
docker compose start node5
sleep 8
```

Refresh the page again — hints should disappear as they are delivered.

---

## 13. Quorum Configuration

The cluster uses N=3, W=2, R=2 by default. You can observe quorum behaviour by examining how many nodes are contacted per operation.

### 13.1 Verify W+R > N (strong consistency) with current config

```bash
curl -s http://localhost:8001/admin/status | jq '.config | {n, w, r, "strong_consistency": (.w + .r > .n)}'
```

**Expected:**

```json
{
  "n": 3,
  "w": 2,
  "r": 2,
  "strong_consistency": true
}
```

---

### 13.2 Observe quorum failure when too many nodes are down

Stop 3 nodes so only 2 remain alive — fewer than W=2 needed for the write:

```bash
docker compose stop node3 node4 node5
sleep 12  # wait for gossip to mark them dead

# Attempt a write — should fail (only 2 nodes alive, W=2 may or may not be met
# depending on which nodes hold the key's replicas)
curl -s -X PUT http://localhost:8001/key/quorum-test \
  -H "Content-Type: application/json" \
  -d '{"value": "will-this-work"}' | jq
```

Depending on which 2 alive nodes happen to be the intended replicas for this key, the write may succeed with exactly W=2 acks, or fail with 503 if neither alive node is a replica.

If you see `503`:

```json
{ "detail": "write quorum not satisfied" }
```

This is the expected failure mode — the system correctly refuses to accept a write it cannot durably replicate.

```bash
# Restart the cluster
docker compose start node3 node4 node5
```

---

## 14. Cleanup

```bash
# Stop all containers, preserve data volumes
make dev-down

# Stop all containers AND delete all data volumes (full reset)
make dev-clean
```

After `make dev-clean`, the next `make dev` starts with completely empty nodes.

---

## 15. Troubleshooting

### Smoke test fails — node not responding

```bash
# Check container status
docker compose ps

# View a specific node's logs
docker compose logs node1 --tail 50

# Restart a single node
docker compose restart node1
```

---

### `curl` returns connection refused

The container may still be starting. Wait 10 s and retry. If it still fails:

```bash
docker compose logs node1 | grep -i error
```

Common cause: `/data` volume permission error. Run `make dev-clean` then `make dev`.

---

### All nodes report `1 alive` immediately after start

This is expected — nodes start knowing only themselves. Give gossip 3–5 seconds to propagate. Retry `make smoke-test`.

---

### Write returns 503 with healthy cluster

503 means the write quorum (W=2) was not met. This is extremely rare with 5 nodes and N=3. Possible cause: a node is still SUSPECTED from a previous test. Check:

```bash
curl -s http://localhost:8001/admin/status | jq '.membership | {alive, suspected, dead}'
```

If `suspected > 0`, wait for gossip to resolve or restart the affected container.

---

### Frontend shows "Could not reach cluster"

The frontend contacts `http://localhost:8001` (via `NEXT_PUBLIC_NODE_URL`). Verify node1 is running:

```bash
curl -s http://localhost:8001/admin/status | jq '.status'
```

If node1 is down, start it with `docker compose start node1`.

---

### Hints are not delivered after node recovery

Hint delivery is triggered by the gossip cycle detecting the recovery. Wait 3–5 seconds. If hints still don't deliver after 15 s:

```bash
# Check gossip is running by watching heartbeat increment
curl -s http://localhost:8001/admin/status | jq '.membership.members[] | select(.node_id == "node3") | .heartbeat'
sleep 3
curl -s http://localhost:8001/admin/status | jq '.membership.members[] | select(.node_id == "node3") | .heartbeat'
```

If the heartbeat is not increasing for node3, it has not been marked alive yet. Give it more time or check `docker compose logs node3`.

---

### Integration tests fail when cluster is running

```bash
cd backend && python3.12 -m pytest tests/integration/ -v --tb=short
```

If tests fail with connection errors, ensure all 5 nodes pass the health check:

```bash
make smoke-test
```

If one node is unhealthy, restart it and wait for gossip convergence before re-running.
