from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from anti_entropy.sync_service import AntiEntropyService
from config import Config
from gossip.gossip_service import GossipService
from gossip.membership import MembershipList
from replication.hinted_handoff import HintedHandoff
from replication.replicator import Replicator
from ring.hash_ring import HashRing
from storage.engine import StorageEngine
from api import admin, client, internal


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = Config.from_env()

    # Storage
    engine = StorageEngine(Path(cfg.data_dir), flush_threshold=cfg.cache_flush_threshold)

    # Hash ring — populated from self + seeds declared at startup
    ring = HashRing(vnode_count=cfg.vnode_count)
    ring.add_node(cfg.node_id)

    # Membership list
    membership = MembershipList(self_id=cfg.node_id, failure_timeout_s=cfg.failure_timeout_s)
    membership.add_self(host=cfg.node_host, port=cfg.node_port)

    for seed in cfg.seed_nodes:
        parts = seed.rsplit(":", 1)
        seed_host, seed_port = parts[0], int(parts[1])
        seed_node_id = seed_host
        membership.add_seed(seed_node_id, seed_host, seed_port)
        ring.add_node(seed_node_id)

    # Services
    handoff = HintedHandoff(Path(cfg.data_dir))
    replicator = Replicator(
        self_id=cfg.node_id,
        membership=membership,
        ring=ring,
        engine=engine,
        n=cfg.n,
        w=cfg.w,
        r=cfg.r,
    )
    gossip_svc = GossipService(membership=membership, interval_s=cfg.heartbeat_interval_s)
    anti_entropy_svc = AntiEntropyService(
        self_id=cfg.node_id,
        membership=membership,
        ring=ring,
        engine=engine,
        n=cfg.n,
        interval_s=30.0,
    )

    # Inject into app state
    app.state.config = cfg
    app.state.engine = engine
    app.state.ring = ring
    app.state.membership = membership
    app.state.replicator = replicator
    app.state.handoff = handoff

    # Start background tasks
    gossip_svc.start()
    anti_entropy_svc.start()
    await gossip_svc.bootstrap(cfg.seed_nodes)

    yield

    gossip_svc.stop()
    anti_entropy_svc.stop()


def create_app() -> FastAPI:
    _app = FastAPI(title="KV Store Node", lifespan=lifespan)
    _app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    _app.include_router(client.router, prefix="/key", tags=["client"])
    _app.include_router(admin.router, prefix="/admin", tags=["admin"])
    _app.include_router(internal.router, prefix="/internal", tags=["internal"])
    return _app


app = create_app()
