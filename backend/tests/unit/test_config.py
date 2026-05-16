import pytest
from unittest.mock import patch
from config import Config

BASE_ENV = {
    "NODE_ID": "node1",
    "NODE_HOST": "localhost",
    "NODE_PORT": "8000",
    "SEED_NODES": "node2:8000,node3:8000",
}


def test_reads_required_and_explicit_fields():
    with patch.dict("os.environ", BASE_ENV, clear=True):
        cfg = Config.from_env()

    assert cfg.node_id == "node1"
    assert cfg.node_host == "localhost"
    assert cfg.node_port == 8000
    assert cfg.seed_nodes == ["node2:8000", "node3:8000"]


def test_default_quorum_params():
    with patch.dict("os.environ", {"NODE_ID": "node1"}, clear=True):
        cfg = Config.from_env()

    assert cfg.n == 3
    assert cfg.w == 2
    assert cfg.r == 2
    assert cfg.vnode_count == 10
    assert cfg.cache_flush_threshold == pytest.approx(0.80)
    assert cfg.heartbeat_interval_s == pytest.approx(1.0)
    assert cfg.failure_timeout_s == pytest.approx(10.0)
    assert cfg.data_dir == "/data"


def test_empty_seed_nodes():
    with patch.dict("os.environ", {"NODE_ID": "node1", "SEED_NODES": ""}, clear=True):
        cfg = Config.from_env()

    assert cfg.seed_nodes == []


def test_seed_nodes_strips_whitespace():
    env = {"NODE_ID": "node1", "SEED_NODES": " node2:8000 , node3:8000 "}
    with patch.dict("os.environ", env, clear=True):
        cfg = Config.from_env()

    assert cfg.seed_nodes == ["node2:8000", "node3:8000"]


def test_missing_node_id_raises():
    with patch.dict("os.environ", {}, clear=True):
        with pytest.raises(KeyError):
            Config.from_env()


def test_custom_quorum_params():
    env = {**BASE_ENV, "N": "5", "W": "3", "R": "3", "VNODE_COUNT": "20"}
    with patch.dict("os.environ", env, clear=True):
        cfg = Config.from_env()

    assert cfg.n == 5
    assert cfg.w == 3
    assert cfg.r == 3
    assert cfg.vnode_count == 20
