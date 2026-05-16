from fastapi import APIRouter, Request
from config import Config

router = APIRouter()


@router.get("/status")
async def status(request: Request) -> dict:
    cfg: Config = request.app.state.config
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
    }
