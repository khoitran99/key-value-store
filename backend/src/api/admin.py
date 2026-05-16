from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/status")
async def status(request: Request) -> dict:
    cfg = request.app.state.config
    membership = request.app.state.membership
    return {
        "node_id": cfg.node_id,
        "host": cfg.node_host,
        "port": cfg.node_port,
        "status": "ok",
        "config": {
            "n": cfg.n,
            "w": cfg.w,
            "r": cfg.r,
            "vnode_count": cfg.vnode_count,
            "seed_nodes": cfg.seed_nodes,
        },
        "membership": membership.summary(),
    }


@router.get("/ring")
async def ring_state(request: Request) -> dict:
    ring = request.app.state.ring
    positions = ring.positions()
    return {
        "nodes": sorted(ring.nodes),
        "vnode_count": len(positions),
        # Return positions as string keys (JSON keys must be strings)
        "positions": {str(k): v for k, v in positions.items()},
    }


@router.get("/hints")
async def hints(request: Request) -> dict:
    handoff = request.app.state.handoff
    return {
        "pending": handoff.all_pending(),
        "total": sum(handoff.all_pending().values()),
    }
