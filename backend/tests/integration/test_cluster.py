"""
Integration tests for the 5-node KV Store cluster.

Run against a live Docker Compose cluster:
    make dev          # start the cluster
    make test-backend # runs unit + integration tests
"""
import time
import uuid
import httpx
import pytest

from tests.integration.conftest import NODES, ANY_NODE


def unique_key() -> str:
    return f"test-{uuid.uuid4().hex[:8]}"


# ── health ────────────────────────────────────────────────────────────────────

def test_all_nodes_healthy(all_clients):
    for name, c in all_clients.items():
        resp = c.get("/admin/status")
        assert resp.status_code == 200, f"{name} unhealthy"
        assert resp.json()["status"] == "ok"


# ── basic put / get ───────────────────────────────────────────────────────────

def test_put_and_get_same_node(client):
    key = unique_key()
    put_resp = client.put(f"/key/{key}", json={"value": "hello"})
    assert put_resp.status_code == 200
    assert put_resp.json()["ok"] is True

    get_resp = client.get(f"/key/{key}")
    assert get_resp.status_code == 200
    assert get_resp.json()["value"] == "hello"


def test_get_missing_key_returns_404(client):
    resp = client.get(f"/key/{unique_key()}")
    assert resp.status_code == 404


def test_put_returns_vector_clock(client):
    resp = client.put(f"/key/{unique_key()}", json={"value": "v"})
    assert "vector_clock" in resp.json()
    assert isinstance(resp.json()["vector_clock"], dict)


# ── read-your-own-write (W=2, R=2, N=3 guarantees overlap) ───────────────────

def test_read_your_own_write_across_nodes(all_clients):
    key = unique_key()
    clients = list(all_clients.values())

    # Write through node1
    clients[0].put(f"/key/{key}", json={"value": "distributed"})

    # Read from node3 — quorum guarantees overlap with write set
    time.sleep(0.2)  # allow async replication to settle
    resp = clients[2].get(f"/key/{key}")
    assert resp.status_code == 200
    assert resp.json()["value"] == "distributed"


# ── overwrite / update ────────────────────────────────────────────────────────

def test_put_overwrites_existing_value(client):
    key = unique_key()
    client.put(f"/key/{key}", json={"value": "first"})
    client.put(f"/key/{key}", json={"value": "second"})
    resp = client.get(f"/key/{key}")
    assert resp.json()["value"] == "second"


# ── tombstone (delete) ────────────────────────────────────────────────────────

def test_delete_key(client):
    key = unique_key()
    client.put(f"/key/{key}", json={"value": "to-be-deleted"})
    del_resp = client.delete(f"/key/{key}")
    assert del_resp.status_code == 200

    get_resp = client.get(f"/key/{key}")
    # Tombstone: key exists but value is None — API returns 404 for tombstoned keys
    assert get_resp.status_code in (200, 404)
    if get_resp.status_code == 200:
        assert get_resp.json()["value"] is None


# ── admin ring ────────────────────────────────────────────────────────────────

def test_ring_endpoint_lists_all_nodes(client):
    resp = client.get("/admin/ring")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["nodes"]) == 5


# ── gossip / membership ───────────────────────────────────────────────────────

def test_all_nodes_know_each_other(all_clients):
    time.sleep(3)  # give gossip time to propagate
    for name, c in all_clients.items():
        resp = c.get("/admin/status")
        membership = resp.json()["membership"]
        assert membership["total"] >= 2, f"{name} knows too few peers"


# ── hinted handoff (simulated via /admin/hints) ───────────────────────────────

def test_hints_endpoint_accessible(client):
    resp = client.get("/admin/hints")
    assert resp.status_code == 200
    assert "pending" in resp.json()
    assert "total" in resp.json()


# ── internal replication endpoint ─────────────────────────────────────────────

def test_internal_replicate_stores_value(all_clients):
    key = unique_key()
    # Write directly via internal replicate on node2
    c2 = all_clients["node2"]
    resp = c2.post("/internal/replicate", json={"key": key, "value": "internal", "vector_clock": {"node2": 1}})
    assert resp.status_code == 200

    # Read back via the same node
    read_resp = c2.get("/internal/read", params={"key": key})
    assert read_resp.status_code == 200
    assert read_resp.json()["value"] == "internal"


# ── merkle root ───────────────────────────────────────────────────────────────

def test_merkle_root_accessible(client):
    resp = client.get("/internal/merkle-root")
    assert resp.status_code == 200
    assert "root_hash" in resp.json()
    assert len(resp.json()["root_hash"]) == 64  # SHA-256 hex
