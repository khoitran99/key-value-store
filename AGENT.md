# AGENT.md — Key-Value Store

Guidance for AI agents working in this repository. Read this before touching any code.

---

## Project Summary

A distributed key-value store for a URL Shortener. Core design: decentralized node ring (consistent hashing), quorum-based consistency (N/W/R), gossip failure detection, vector clock conflict resolution, and an LSM-style storage engine (commit log → memory cache → SSTable).

Full architecture and requirements are in [README.md](./README.md). Read it first.

---

## Implementation Language

**Python 3.11+** is the default. Do not switch languages without asking. Use the standard library where possible; prefer minimal third-party dependencies.

---

## Module Boundaries

Each subdirectory under `src/` maps to one responsibility. Do not leak logic across boundaries — the coordinator calls into other modules, not the reverse.

| Module | Owns |
|---|---|
| `coordinator` | Request routing, proxy between client and ring |
| `ring` | Consistent hashing, node placement, virtual nodes |
| `replication` | Async fan-out writes, hinted handoff, tracking hints |
| `consistency` | Quorum counting (W/R/N), vector clock operations |
| `gossip` | Membership list, heartbeat generation and propagation |
| `storage` | Commit log, in-memory cache, bloom filter, SSTable read/write |
| `anti_entropy` | Merkle tree construction and comparison, replica sync |

---

## Key Invariants

These must hold at all times. Do not break them:

1. **Every write is appended to the commit log before any other step.** No write is considered in-flight without a log entry.
2. **Quorum is computed against N live replicas, not N total slots.** Sloppy quorum applies: skip offline nodes, use the next healthy ones.
3. **Hinted handoff writes must record the intended target node.** The hint must be delivered when that node recovers.
4. **Vector clocks are per key, not global.** Each key has its own `[(server, version)]` list.
5. **Bloom filter is per SSTable.** A false positive causes an unnecessary disk read — acceptable. A false negative is a bug.
6. **Merkle leaves hash individual key-value pairs.** The tree is rebuilt after each SSTable flush, not lazily.

---

## Coding Conventions

- **No comments explaining what code does** — name things clearly instead.
- **One short comment only for non-obvious WHY**: hidden constraints, workarounds, subtle invariants.
- No docstrings longer than one line.
- No dead code, no TODO stubs, no placeholder implementations left in a commit.
- Prefer raising explicit exceptions over returning `None` as an error signal.
- All public functions must have type annotations.
- Configuration values (N, W, R, timeouts, thresholds) must come from a central config object — never hardcoded in business logic.

---

## Testing Approach

- Unit tests live alongside source files in `tests/` mirroring the `src/` structure.
- **Do not mock the storage layer in integration tests** — use a real in-memory or temp-file backend.
- Quorum and replication tests must simulate real node failures (mark nodes offline), not mock the quorum counter.
- Anti-entropy tests must verify Merkle tree divergence detection with actual diverged data sets.
- Each gossip test must run at least 3 nodes to be meaningful.

---

## What NOT to Implement (Scope Limits)

Unless the user explicitly asks, do not implement:

- A network transport layer (HTTP, gRPC, TCP) — use in-process function calls until the user asks to wire up networking.
- Authentication or authorization.
- Compaction of SSTables (mention it as a known gap, don't implement speculatively).
- A client SDK — the `get`/`put` API is the boundary.

---

## Configuration Schema

All tunable parameters live in a single config object. Defaults:

```python
N = 3        # replicas
W = 2        # write quorum
R = 2        # read quorum
heartbeat_interval_s = 1
failure_timeout_s = 10
cache_flush_threshold = 0.80   # flush when cache is 80% full
bloom_filter_error_rate = 0.01
```

Strong consistency requires `W + R > N`. Validate this at startup if the mode is set to `strong`.

---

## Change Checklist

Before marking any task done:

- [ ] Invariants above still hold.
- [ ] No hardcoded config values introduced.
- [ ] New module has a corresponding test file.
- [ ] Type annotations present on all new public functions.
- [ ] No cross-module boundary violations.
