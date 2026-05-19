# Issues Log

A running record of every bug found during manual testing, what caused it, and how it was fixed. Written to be understandable even if you are new to distributed systems.

---

## Issue 1 — Docker build fails: `next.config.ts` not supported

**Symptom**
```
Error: Configuring Next.js via 'next.config.ts' is not supported.
Please replace the file with 'next.config.js' or 'next.config.mjs'.
```

**What happened**
The frontend's Next.js configuration file was named `next.config.ts` (TypeScript). The version of Next.js installed inside the Docker image was old enough that it did not yet support TypeScript config files — it only understood `.js` or `.mjs` files.

**Root cause**
A version mismatch between the local Next.js version (which supports `.ts` config) and the one installed inside the Docker container (which does not).

**Fix**
Renamed `frontend/next.config.ts` → `frontend/next.config.mjs` and rewrote it using plain JavaScript syntax with a JSDoc type hint instead of TypeScript types.

---

## Issue 2 — Docker build fails: BigInt literals require ES2020

**Symptom**
```
Type error: BigInt literals are not available when targeting lower than ES2020.
  const MAX_HASH = 2n ** 256n;
```

**What happened**
The code in `src/app/ring/page.tsx` uses BigInt literals (numbers with an `n` suffix, like `2n` or `256n`). These are a JavaScript feature introduced in ES2020. TypeScript was compiling the code targeting an older JavaScript version (ES5 by default when no `target` is set), which does not support BigInt.

**Root cause**
The `tsconfig.json` file was missing a `"target"` field. Without it, TypeScript defaults to ES5 — very old JavaScript that predates BigInt.

**Fix**
Added `"target": "ES2020"` to `frontend/tsconfig.json` so TypeScript knows it is allowed to use modern JavaScript features including BigInt.

---

## Issue 3 — Docker build fails: `/app/public` directory not found

**Symptom**
```
failed to compute cache key: "/app/public": not found
```

**What happened**
The `frontend/Dockerfile` had a line that copies the `public/` folder from the build stage into the final image. But the `public/` folder had never been created in the project — Next.js creates it by convention but does not require it to exist if you have no static assets.

**Root cause**
Docker's `COPY` instruction fails hard if the source path does not exist. The Dockerfile assumed `public/` would always be there, but there was nothing creating it.

**Fix**
Created `frontend/public/.gitkeep` — an empty placeholder file inside a new `public/` directory. The `.gitkeep` convention is a common trick to commit an otherwise-empty folder to Git. Docker's `COPY` now finds the directory and succeeds.

---

## Issue 4 — Writing a key returns "write quorum not satisfied"

**Symptom**
```json
{ "detail": "write quorum not satisfied" }
```

**Background: what is a write quorum?**
This is a distributed system concept. Instead of having one server store your data, this project spreads data across multiple nodes (servers). A "quorum" means a majority. For a write to succeed, at least W nodes (set to 2 in this project) must confirm they saved the data. If fewer than W nodes are reachable and healthy, the write is rejected.

**What happened**
Each node needs to know about its peers so it can contact them. At startup, each node is given a list of "seed nodes" — the addresses of its peers — in the format `host:port` (e.g. `node2:8000`).

The code was using the full `host:port` string as the node's identity (its ID) in the routing ring. But gossip messages — the heartbeats nodes send each other to say "I'm alive" — identify nodes by their short `NODE_ID` (e.g. just `node2`).

So the ring had entries named `"node2:8000"` but incoming heartbeats updated entries named `"node2"`. These were treated as completely different nodes. The `"node2:8000"` entries never got heartbeat updates, so after 10 seconds they were marked as DEAD by the failure detector. With all peers appearing dead, the node could not reach quorum.

**Root cause**
In `backend/src/main.py`, seed nodes were registered in the hash ring using `seed_node_id = seed` (the full `"host:port"` string) instead of `seed_node_id = seed_host` (just the hostname, which matches `NODE_ID`).

**Fix**
Changed `seed_node_id = seed` → `seed_node_id = seed_host` so the ring and membership list use the same identifier for each node.

---

## Issue 5 — Reading a deleted key returns `{"value": null}` instead of 404

**Symptom**
After deleting a key, `GET /key/greeting` returned:
```json
{ "key": "greeting", "value": null, "vector_clock": { "node1": 3 } }
```
Expected: HTTP 404.

**Background: what is a tombstone?**
In distributed systems, you cannot simply delete a record by erasing it. Other nodes might still have a copy and could re-sync the old value back. Instead, a delete writes a special marker called a **tombstone** — a record that says "this key was intentionally deleted". The value is set to `null` as the marker.

**What happened**
The `GET` endpoint checked `if result is None` to decide whether to return 404. But after a delete, `result` is a `VersionedValue` object (not `None`) — it just has `value = null` inside it. The check passed (result was not None), so the endpoint returned the tombstone as a normal response with `value: null`.

**Root cause**
The 404 check in `backend/src/api/client.py` only guarded against "key never existed" (`result is None`) but not "key was deleted" (`result.value is None`).

**Fix**
Changed the condition to `if result is None or result.value is None` so both cases return 404.

---

## Issue 6 — Deleted keys reappear after 30+ minutes (anti-entropy not syncing)

**Symptom**
After deleting a key, nodes 2 and 3 still returned the old value even after waiting 30 minutes. Anti-entropy (the background repair process) was supposed to sync the deletion to all nodes within 30 seconds.

**Background: what is anti-entropy?**
In a distributed system, nodes can temporarily get out of sync — one node might miss a write due to a network hiccup. Anti-entropy is a background process that periodically compares each node's data with its peers and pushes any missing updates. This project uses a Merkle tree to efficiently spot differences.

**What happened**
The anti-entropy service was selecting peers to sync with using this logic:
```python
replica_peers = set(self._ring.get_replicas(self._self_id, self._n)) - {self._self_id}
```
`get_replicas(key, n)` takes a **key** and returns the N nodes responsible for storing that key. Here, `self._self_id` (e.g. `"node1"`) was passed as if it were a key. This finds the N nodes responsible for the hash position of the string `"node1"` — which is a random position in the ring with no connection to the actual data this node holds.

In a 5-node cluster, this might return only 1 or 2 peers that happen to be near that position. The nodes that actually held the stale data were never contacted.

**Root cause**
Wrong argument passed to `get_replicas`. The method expects a data key to route, not a node ID. Passing a node ID picks arbitrary peers unrelated to data locality.

**Fix**
Replaced the broken peer selection with a simple "sync with all alive peers":
```python
alive_peers = {m.node_id: m for m in self._membership.get_alive() if m.node_id != self._self_id}
```
Every node now syncs with every other alive node, guaranteeing no node is ever skipped.

---

## Issue 7 — Concurrent writes: newer value does not win; stale replications overwrite fresher data

**Symptom**
After writing `"hello again"` via node1, then `"hello again 1"` via node2, then `"hello again 3"` via node4, reading from node1 still returned the original `"hello again"`. Expected: `"hello again 3"` (the latest write).

**Background: concurrent writes and vector clocks**
In a distributed system, two writes are "concurrent" if neither happened strictly after the other — they both started without knowing about each other. This project uses **vector clocks** to detect this. When two vector clocks cannot be compared (e.g. `{node1:3, node2:1}` vs `{node1:3, node4:1}` — node2 is ahead in one, node4 is ahead in the other), they are concurrent. The system breaks the tie using **Last Write Wins (LWW)** — whichever write has the later wall-clock timestamp wins.

**What happened**
The `engine.put()` method in `backend/src/storage/engine.py` stored any incoming write unconditionally, with no version check. This caused two problems:

1. **Stale replications overwrite fresh data.** Imagine node1 has version 3 of a key. A delayed replication from an old write (version 2) arrives late — perhaps via anti-entropy. Without a version check, version 3 is silently overwritten by version 2, losing the newer data permanently.

2. **Write ordering becomes unpredictable.** Multiple concurrent writes replicate to the same nodes in parallel. Without guarding against going backwards in time, the "winner" at each node depends entirely on which HTTP request arrived last — which is non-deterministic and inconsistent across nodes.

**Root cause**
`storage/engine.py`'s `put()` method had no guard: it always wrote, even if the incoming data was older than what was already stored.

**Fix**
Added a vector clock check before writing. If the existing stored version **strictly dominates** the incoming version (i.e. it is provably newer on every dimension), the incoming write is rejected:
```python
if existing and self._vc_after(existing.vector_clock, vector_clock):
    return  # reject: existing is strictly newer
```
Concurrent writes (where neither dominates) are still accepted and resolved at read time via LWW — this is intentional and correct.

---

## Issue 8 — Anti-entropy pushes keys to nodes that are not ring replicas

**Symptom**
Over time, every node accumulates a copy of every key in the cluster, regardless of what the hash ring says each node is responsible for.

**Background: what is ring ownership?**
The hash ring decides which N nodes are responsible for storing each key. If there are 5 nodes and N=3, only 3 specific nodes should hold any given key. The other 2 nodes have no business storing it.

**What happened**
The `_push_data` method in `backend/src/anti_entropy/sync_service.py` pushed every key it held to the peer node with no ring ownership check:
```python
for key, sv in self._engine.get_all_entries().items():
    await client.post(...)   # sent everything, no filter
```
If node2 had keys A, B, C and node5 was only a replica for key A, node2 would still push B and C to node5. After enough anti-entropy cycles, every node held every key — defeating the entire purpose of distributing data across the ring.

**Root cause**
`_push_data` did not check whether the target peer was actually one of the N ring replicas for each key before pushing it.

**Fix**
Added a ring ownership check before each push:
```python
if peer_node_id not in self._ring.get_replicas(key, self._n):
    continue  # peer is not a replica for this key — don't push
```
Only keys where the peer is a designated replica are pushed.

---

## Issue 9 — Restarted node stays DEAD forever; gossip merge rejects its heartbeats

**Symptom**
After stopping and restarting a node, it remained `"status": "dead"` in all other nodes' membership views indefinitely, even after waiting well past the gossip interval.

**Background: what is a heartbeat?**
Every second, each node increments a counter called a heartbeat and broadcasts it to peers via gossip. Other nodes use this counter to track whether a node is still alive — if the counter stops increasing, the node is suspected dead.

**What happened**
When a node restarts, its heartbeat counter resets to 0 (fresh process, no memory of the past). But the rest of the cluster still remembers the node's last heartbeat from before it failed — say, 50. The gossip merge check was:
```python
if existing is None or entry.heartbeat > existing.heartbeat:
```
The restarted node sends heartbeat `0`. The cluster remembers heartbeat `50`. Since `0 < 50`, the condition is False — the gossip from the restarted node is silently ignored. The node stays DEAD forever and hints are never delivered.

**Root cause**
The heartbeat comparison did not account for the case where a node has restarted and legitimately has a lower heartbeat than what was previously recorded.

**Fix**
For nodes that are already marked DEAD, reset the comparison baseline to 0. Any incoming heartbeat (even 1 from a fresh restart) is then accepted and the node is marked ALIVE:
```python
baseline = 0 if (existing and existing.status == NodeStatus.DEAD) else (existing.heartbeat if existing else -1)
if existing is None or entry.heartbeat > baseline:
    entry.status = NodeStatus.ALIVE
    self._members[entry.node_id] = entry
```
