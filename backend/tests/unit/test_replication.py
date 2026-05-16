"""Unit tests for Replicator (quorum logic + sloppy quorum).

Inter-node HTTP calls are not exercised here — those are covered by integration
tests in Phase 10. These tests verify the coordinator logic that lives entirely
within a single node process.
"""
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from gossip.membership import MembershipList, NodeStatus
from ring.hash_ring import HashRing
from replication.replicator import Replicator
from storage.engine import StorageEngine


def make_ring(nodes: list[str]) -> HashRing:
    ring = HashRing(vnode_count=10)
    for n in nodes:
        ring.add_node(n)
    return ring


def make_membership(self_id: str, all_nodes: list[str]) -> MembershipList:
    ml = MembershipList(self_id=self_id, failure_timeout_s=30.0)
    ml.add_self("localhost", 8000)
    for i, nid in enumerate(all_nodes):
        if nid != self_id:
            ml.add_seed(nid, "localhost", 8001 + i)
    return ml


def make_replicator(tmp_path: Path, self_id: str = "n1", n: int = 3, w: int = 2, r: int = 2) -> Replicator:
    nodes = ["n1", "n2", "n3", "n4", "n5"]
    ring = make_ring(nodes)
    membership = make_membership(self_id, nodes)
    engine = StorageEngine(tmp_path)
    return Replicator(self_id=self_id, membership=membership, ring=ring, engine=engine, n=n, w=w, r=r)


# ── intended replicas ─────────────────────────────────────────────────────────

def test_intended_replicas_returns_n(tmp_path):
    rep = make_replicator(tmp_path)
    replicas = rep.intended_replicas("some-key")
    assert len(replicas) == 3
    assert len(set(replicas)) == 3


def test_intended_replicas_deterministic(tmp_path):
    rep = make_replicator(tmp_path)
    assert rep.intended_replicas("key") == rep.intended_replicas("key")


# ── sloppy quorum (healthy_replicas) ─────────────────────────────────────────

def test_healthy_replicas_skips_dead_nodes(tmp_path):
    nodes = ["n1", "n2", "n3", "n4", "n5"]
    ring = make_ring(nodes)
    membership = make_membership("n1", nodes)
    engine = StorageEngine(tmp_path)
    rep = Replicator("n1", membership, ring, engine, n=3, w=2, r=2)

    # find which nodes are intended for a key and kill the first one
    key = "test-key"
    intended = rep.intended_replicas(key)
    victim = next(nid for nid in intended if nid != "n1")
    membership.get(victim).status = NodeStatus.DEAD

    healthy = rep.healthy_replicas(key)
    assert victim not in healthy
    assert len(healthy) == 3  # sloppy quorum fills from next node on ring


def test_healthy_replicas_at_most_n(tmp_path):
    rep = make_replicator(tmp_path, n=3)
    assert len(rep.healthy_replicas("any-key")) <= 3


# ── local write (self is coordinator + replica) ───────────────────────────────

@pytest.mark.asyncio
async def test_write_self_replica_succeeds(tmp_path):
    nodes = ["n1", "n2", "n3", "n4", "n5"]
    ring = make_ring(nodes)
    membership = make_membership("n1", nodes)
    engine = StorageEngine(tmp_path)
    rep = Replicator("n1", membership, ring, engine, n=3, w=1, r=1)

    # Patch remote replicate to always succeed so w=1 is achievable
    with patch.object(rep, "_replicate", new=AsyncMock(return_value=True)):
        ok = await rep.write("hello", "world", {"n1": 1})

    assert ok is True
    # Check that if n1 IS one of the replicas, local engine has the value
    if "n1" in rep.intended_replicas("hello"):
        assert engine.get("hello") is not None


@pytest.mark.asyncio
async def test_write_fails_if_not_enough_acks(tmp_path):
    nodes = ["n1", "n2", "n3", "n4", "n5"]
    ring = make_ring(nodes)
    membership = make_membership("n1", nodes)
    # Kill all non-self nodes so only 1 ack possible
    for nid in nodes:
        if nid != "n1":
            membership.get(nid).status = NodeStatus.DEAD
    engine = StorageEngine(tmp_path)
    rep = Replicator("n1", membership, ring, engine, n=3, w=2, r=2)

    ok = await rep.write("key", "value", {})
    # Only n1 alive — at best 1 ack — w=2 not satisfied
    assert ok is False


# ── hinted handoff integration ────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_write_creates_hints_for_skipped_nodes(tmp_path):
    from replication.hinted_handoff import HintedHandoff
    nodes = ["n1", "n2", "n3", "n4", "n5"]
    ring = make_ring(nodes)
    membership = make_membership("n1", nodes)
    engine = StorageEngine(tmp_path)
    rep = Replicator("n1", membership, ring, engine, n=3, w=1, r=1)
    handoff = HintedHandoff(tmp_path)

    key = "hinted-key"
    intended = rep.intended_replicas(key)
    # Kill one intended replica (not self)
    victim = next(nid for nid in intended if nid != "n1")
    membership.get(victim).status = NodeStatus.DEAD

    with patch.object(rep, "_replicate", new=AsyncMock(return_value=True)):
        await rep.write(key, "val", {"n1": 1}, hint_writer=handoff)

    assert handoff.pending_count(victim) == 1
