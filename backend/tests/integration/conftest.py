"""
Integration test fixtures.

Requires the Docker Compose cluster to be running:
    make dev

All tests in this directory are skipped automatically if the cluster is
unreachable so they don't break local unit-test runs.
"""
import pytest
import httpx

NODES = {
    "node1": "http://localhost:8001",
    "node2": "http://localhost:8002",
    "node3": "http://localhost:8003",
    "node4": "http://localhost:8004",
    "node5": "http://localhost:8005",
}
ANY_NODE = NODES["node1"]


def cluster_reachable() -> bool:
    try:
        resp = httpx.get(f"{ANY_NODE}/admin/status", timeout=2.0)
        return resp.status_code == 200
    except Exception:
        return False


@pytest.fixture(scope="session", autouse=True)
def require_cluster():
    if not cluster_reachable():
        pytest.skip("Docker Compose cluster not running — start with `make dev`")


@pytest.fixture
def client() -> httpx.Client:
    with httpx.Client(base_url=ANY_NODE, timeout=5.0) as c:
        yield c


@pytest.fixture
def all_clients() -> dict[str, httpx.Client]:
    clients = {name: httpx.Client(base_url=url, timeout=5.0) for name, url in NODES.items()}
    yield clients
    for c in clients.values():
        c.close()
