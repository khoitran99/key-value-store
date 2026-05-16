from unittest.mock import patch
from fastapi.testclient import TestClient


def _env(tmp_path, node_id: str = "test-node", **extra) -> dict:
    return {
        "NODE_ID": node_id,
        "NODE_HOST": "localhost",
        "NODE_PORT": "8000",
        "SEED_NODES": "",
        "DATA_DIR": str(tmp_path),
        **extra,
    }


def test_status_returns_node_id(tmp_path):
    with patch.dict("os.environ", _env(tmp_path, "n1"), clear=True):
        from main import create_app
        with TestClient(create_app()) as client:
            resp = client.get("/admin/status")

    assert resp.status_code == 200
    body = resp.json()
    assert body["node_id"] == "n1"
    assert body["status"] == "ok"


def test_status_returns_config_summary(tmp_path):
    env = _env(tmp_path, "n2", SEED_NODES="", N="5", W="3", R="3")
    with patch.dict("os.environ", env, clear=True):
        from main import create_app
        with TestClient(create_app()) as client:
            resp = client.get("/admin/status")

    body = resp.json()
    assert body["config"]["n"] == 5
    assert body["config"]["w"] == 3


def test_unknown_route_returns_404(tmp_path):
    with patch.dict("os.environ", _env(tmp_path), clear=True):
        from main import create_app
        with TestClient(create_app()) as client:
            resp = client.get("/nonexistent")

    assert resp.status_code == 404


def test_ring_endpoint_returns_nodes(tmp_path):
    with patch.dict("os.environ", _env(tmp_path, "n1"), clear=True):
        from main import create_app
        with TestClient(create_app()) as client:
            resp = client.get("/admin/ring")

    assert resp.status_code == 200
    body = resp.json()
    assert "n1" in body["nodes"]


def test_hints_endpoint_returns_empty_initially(tmp_path):
    with patch.dict("os.environ", _env(tmp_path, "n1"), clear=True):
        from main import create_app
        with TestClient(create_app()) as client:
            resp = client.get("/admin/hints")

    assert resp.status_code == 200
    assert resp.json()["total"] == 0
