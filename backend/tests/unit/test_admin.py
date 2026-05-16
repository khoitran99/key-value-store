from unittest.mock import patch
from fastapi.testclient import TestClient


def _make_client(node_id: str = "test-node", **extra_env) -> TestClient:
    env = {
        "NODE_ID": node_id,
        "NODE_HOST": "localhost",
        "NODE_PORT": "8000",
        "SEED_NODES": "node2:8000,node3:8000",
        **extra_env,
    }
    with patch.dict("os.environ", env, clear=True):
        from main import create_app
        return TestClient(create_app())


def test_status_returns_node_id():
    with patch.dict("os.environ", {"NODE_ID": "n1", "NODE_HOST": "h1", "SEED_NODES": ""}, clear=True):
        from main import create_app
        with TestClient(create_app()) as client:
            resp = client.get("/admin/status")

    assert resp.status_code == 200
    body = resp.json()
    assert body["node_id"] == "n1"
    assert body["status"] == "ok"


def test_status_returns_config_summary():
    env = {
        "NODE_ID": "n2",
        "NODE_HOST": "localhost",
        "SEED_NODES": "n1:8000",
        "N": "5",
        "W": "3",
        "R": "3",
    }
    with patch.dict("os.environ", env, clear=True):
        from main import create_app
        with TestClient(create_app()) as client:
            resp = client.get("/admin/status")

    body = resp.json()
    assert body["config"]["n"] == 5
    assert body["config"]["w"] == 3
    assert body["config"]["seed_nodes"] == ["n1:8000"]


def test_unknown_route_returns_404():
    with patch.dict("os.environ", {"NODE_ID": "n1", "SEED_NODES": ""}, clear=True):
        from main import create_app
        with TestClient(create_app()) as client:
            resp = client.get("/nonexistent")

    assert resp.status_code == 404
