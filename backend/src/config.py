from dataclasses import dataclass, field
from os import environ


@dataclass
class Config:
    node_id: str
    node_host: str
    node_port: int
    seed_nodes: list[str]
    n: int
    w: int
    r: int
    vnode_count: int
    cache_flush_threshold: float
    heartbeat_interval_s: float
    failure_timeout_s: float
    data_dir: str

    @classmethod
    def from_env(cls) -> "Config":
        raw_seeds = environ.get("SEED_NODES", "")
        seeds = [s.strip() for s in raw_seeds.split(",") if s.strip()]
        return cls(
            node_id=environ["NODE_ID"],
            node_host=environ.get("NODE_HOST", "localhost"),
            node_port=int(environ.get("NODE_PORT", "8000")),
            seed_nodes=seeds,
            n=int(environ.get("N", "3")),
            w=int(environ.get("W", "2")),
            r=int(environ.get("R", "2")),
            vnode_count=int(environ.get("VNODE_COUNT", "10")),
            cache_flush_threshold=float(environ.get("CACHE_FLUSH_THRESHOLD", "0.80")),
            heartbeat_interval_s=float(environ.get("HEARTBEAT_INTERVAL_S", "1.0")),
            failure_timeout_s=float(environ.get("FAILURE_TIMEOUT_S", "10.0")),
            data_dir=environ.get("DATA_DIR", "/data"),
        )
