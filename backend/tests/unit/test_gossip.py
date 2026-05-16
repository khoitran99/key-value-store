import time
import pytest
from gossip.membership import MembershipList, MemberEntry, NodeStatus


def make_membership(self_id: str = "n1", timeout: float = 10.0) -> MembershipList:
    ml = MembershipList(self_id=self_id, failure_timeout_s=timeout)
    ml.add_self(host="localhost", port=8001)
    return ml


# ── add / seed ────────────────────────────────────────────────────────────────

def test_add_self_is_alive():
    ml = make_membership("n1")
    entry = ml.get("n1")
    assert entry is not None
    assert entry.status == NodeStatus.ALIVE


def test_add_seed_adds_peer():
    ml = make_membership("n1")
    ml.add_seed("n2", "localhost", 8002)
    assert ml.get("n2") is not None


def test_add_seed_does_not_overwrite_existing():
    ml = make_membership("n1")
    ml.add_seed("n2", "localhost", 8002)
    ml.add_seed("n2", "other-host", 9999)  # should be ignored
    assert ml.get("n2").host == "localhost"


# ── increment ─────────────────────────────────────────────────────────────────

def test_increment_self_increases_heartbeat():
    ml = make_membership("n1")
    before = ml.get("n1").heartbeat
    ml.increment_self()
    assert ml.get("n1").heartbeat == before + 1


# ── merge ─────────────────────────────────────────────────────────────────────

def test_merge_adds_unknown_peer():
    ml = make_membership("n1")
    ml.merge([{"node_id": "n2", "host": "h2", "port": 8002, "heartbeat": 5, "updated_at": time.time(), "status": "alive"}])
    assert ml.get("n2") is not None


def test_merge_updates_higher_heartbeat():
    ml = make_membership("n1")
    ml.add_seed("n2", "localhost", 8002)
    ml.merge([{"node_id": "n2", "host": "localhost", "port": 8002, "heartbeat": 99, "updated_at": time.time(), "status": "alive"}])
    assert ml.get("n2").heartbeat == 99


def test_merge_ignores_lower_heartbeat():
    ml = make_membership("n1")
    ml.merge([{"node_id": "n2", "host": "h", "port": 8002, "heartbeat": 10, "updated_at": time.time(), "status": "alive"}])
    ml.merge([{"node_id": "n2", "host": "h", "port": 8002, "heartbeat": 3,  "updated_at": time.time(), "status": "alive"}])
    assert ml.get("n2").heartbeat == 10


def test_merge_never_overwrites_self():
    ml = make_membership("n1")
    before = ml.get("n1").heartbeat
    ml.merge([{"node_id": "n1", "host": "evil", "port": 9999, "heartbeat": 9999, "updated_at": time.time(), "status": "alive"}])
    assert ml.get("n1").heartbeat == before


# ── failure detection ─────────────────────────────────────────────────────────

def test_stale_node_becomes_suspected():
    ml = MembershipList(self_id="n1", failure_timeout_s=0.01)
    ml.add_self("localhost", 8001)
    ml.add_seed("n2", "localhost", 8002)
    # manually backdate n2's updated_at
    ml.get("n2").updated_at = time.time() - 1.0
    ml.check_failures()
    assert ml.get("n2").status == NodeStatus.SUSPECTED


def test_suspected_node_becomes_dead():
    ml = MembershipList(self_id="n1", failure_timeout_s=0.01)
    ml.add_self("localhost", 8001)
    ml.add_seed("n2", "localhost", 8002)
    ml.get("n2").status = NodeStatus.SUSPECTED
    ml.get("n2").updated_at = time.time() - 1.0
    ml.check_failures()
    assert ml.get("n2").status == NodeStatus.DEAD


def test_self_never_suspected():
    ml = MembershipList(self_id="n1", failure_timeout_s=0.01)
    ml.add_self("localhost", 8001)
    ml.get("n1").updated_at = time.time() - 1000.0
    ml.check_failures()
    assert ml.get("n1").status == NodeStatus.ALIVE


# ── alive / random peers ──────────────────────────────────────────────────────

def test_get_alive_excludes_dead():
    ml = make_membership("n1")
    ml.add_seed("n2", "localhost", 8002)
    ml.add_seed("n3", "localhost", 8003)
    ml.get("n2").status = NodeStatus.DEAD
    alive = ml.get_alive()
    ids = {e.node_id for e in alive}
    assert "n2" not in ids
    assert "n3" in ids


def test_random_peers_excludes_self():
    ml = make_membership("n1")
    for i in range(2, 6):
        ml.add_seed(f"n{i}", "localhost", 8000 + i)
    peers = ml.random_peers(10)
    assert all(p.node_id != "n1" for p in peers)


def test_random_peers_respects_count():
    ml = make_membership("n1")
    for i in range(2, 6):
        ml.add_seed(f"n{i}", "localhost", 8000 + i)
    assert len(ml.random_peers(2)) == 2


def test_mark_alive_resets_suspected_status():
    ml = make_membership("n1")
    ml.add_seed("n2", "localhost", 8002)
    ml.get("n2").status = NodeStatus.SUSPECTED
    ml.mark_alive("n2")
    assert ml.get("n2").status == NodeStatus.ALIVE
