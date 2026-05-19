import asyncio

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter()


# ── Gossip ───────────────────────────────────────────────────────────────────

class GossipPayload(BaseModel):
    members: list[dict]
    sender_id: str | None = None


@router.post("/gossip")
async def receive_gossip(payload: GossipPayload, request: Request) -> dict:
    membership = request.app.state.membership
    handoff = request.app.state.handoff

    previously_dead = {e.node_id for e in membership.get_suspected_or_dead()}
    membership.merge(payload.members, sender_id=payload.sender_id)

    # Trigger hint delivery for any node that just came back alive
    now_alive = {e.node_id for e in membership.get_alive()}
    recovered = previously_dead & now_alive
    for node_id in recovered:
        entry = membership.get(node_id)
        if entry and handoff.pending_count(node_id) > 0:
            asyncio.create_task(handoff.deliver(node_id, entry.host, entry.port))

    return {"ok": True}


# ── Replication ───────────────────────────────────────────────────────────────

class ReplicatePayload(BaseModel):
    key: str
    value: str | None
    vector_clock: dict[str, int]


@router.post("/replicate")
async def replicate(payload: ReplicatePayload, request: Request) -> dict:
    request.app.state.engine.put(payload.key, payload.value, payload.vector_clock)
    return {"ok": True}


@router.get("/read")
async def read(key: str, request: Request) -> dict:
    result = request.app.state.engine.get(key)
    if result is None:
        return {}
    return {
        "value": result.value,
        "vector_clock": result.vector_clock,
        "timestamp": result.timestamp,
    }


# ── Anti-Entropy ──────────────────────────────────────────────────────────────

@router.get("/merkle-root")
async def merkle_root(request: Request) -> dict:
    tree = request.app.state.engine.build_merkle_tree()
    return {"root_hash": tree.root_hash}


class SyncRangePayload(BaseModel):
    entries: list[dict]  # [{key, value, vector_clock, timestamp}]


@router.post("/sync-range")
async def sync_range(payload: SyncRangePayload, request: Request) -> dict:
    engine = request.app.state.engine
    applied = 0
    for entry in payload.entries:
        existing = engine.get(entry["key"])
        if existing is None or entry["timestamp"] > existing.timestamp:
            engine.put(entry["key"], entry["value"], entry["vector_clock"])
            applied += 1
    return {"applied": applied}
