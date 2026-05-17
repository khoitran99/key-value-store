from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel

from consistency.vector_clock import VectorClock

router = APIRouter()


class PutRequest(BaseModel):
    value: str


class PutResponse(BaseModel):
    ok: bool
    vector_clock: dict[str, int]


class GetResponse(BaseModel):
    key: str
    value: str | None
    vector_clock: dict[str, int]


@router.put("/{key}", response_model=PutResponse)
async def put_key(key: str, body: PutRequest, request: Request) -> PutResponse:
    replicator = request.app.state.replicator
    cfg = request.app.state.config

    # Increment vector clock for this write on this node
    existing = request.app.state.engine.get(key)
    base_vc = VectorClock.from_dict(existing.vector_clock) if existing else VectorClock()
    new_vc = base_vc.increment(cfg.node_id)

    ok = await replicator.write(key, body.value, new_vc.to_dict(), hint_writer=request.app.state.handoff)
    if not ok:
        raise HTTPException(status_code=503, detail="write quorum not satisfied")
    return PutResponse(ok=True, vector_clock=new_vc.to_dict())


@router.get("/{key}", response_model=GetResponse)
async def get_key(key: str, request: Request) -> GetResponse:
    replicator = request.app.state.replicator
    result = await replicator.read(key)
    if result is None or result.value is None:
        raise HTTPException(status_code=404, detail="key not found or read quorum not satisfied")
    return GetResponse(key=key, value=result.value, vector_clock=result.vector_clock.to_dict())


@router.delete("/{key}", response_model=PutResponse)
async def delete_key(key: str, request: Request) -> PutResponse:
    replicator = request.app.state.replicator
    cfg = request.app.state.config

    existing = request.app.state.engine.get(key)
    base_vc = VectorClock.from_dict(existing.vector_clock) if existing else VectorClock()
    new_vc = base_vc.increment(cfg.node_id)

    ok = await replicator.write(key, None, new_vc.to_dict(), hint_writer=request.app.state.handoff)
    if not ok:
        raise HTTPException(status_code=503, detail="delete quorum not satisfied")
    return PutResponse(ok=True, vector_clock=new_vc.to_dict())
