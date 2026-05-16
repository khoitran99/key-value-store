import pytest
from ring.hash_ring import HashRing


def make_ring(node_ids: list[str], vnode_count: int = 10) -> HashRing:
    ring = HashRing(vnode_count=vnode_count)
    for nid in node_ids:
        ring.add_node(nid)
    return ring


# ── basic correctness ────────────────────────────────────────────────────────

def test_get_replicas_returns_n_distinct_nodes():
    ring = make_ring(["n1", "n2", "n3", "n4", "n5"])
    replicas = ring.get_replicas("mykey", 3)
    assert len(replicas) == 3
    assert len(set(replicas)) == 3


def test_get_replicas_deterministic():
    ring = make_ring(["n1", "n2", "n3"])
    assert ring.get_replicas("hello", 2) == ring.get_replicas("hello", 2)


def test_get_replicas_wraps_around_ring():
    ring = make_ring(["n1", "n2", "n3"])
    # No matter what key we pick, we should always get N replicas
    for key in ["a", "z", "0", "æ", "🔑"]:
        replicas = ring.get_replicas(key, 3)
        assert len(replicas) == 3


def test_get_replicas_fewer_nodes_than_n():
    ring = make_ring(["n1", "n2"])
    replicas = ring.get_replicas("key", 5)
    assert len(replicas) == 2  # only 2 nodes available


def test_empty_ring_returns_empty():
    ring = HashRing()
    assert ring.get_replicas("key", 3) == []


# ── virtual nodes ────────────────────────────────────────────────────────────

def test_vnode_count_positions_on_ring():
    ring = make_ring(["n1"], vnode_count=10)
    assert len(ring.positions()) == 10


def test_five_nodes_ten_vnodes_each():
    ring = make_ring(["n1", "n2", "n3", "n4", "n5"], vnode_count=10)
    assert len(ring.positions()) == 50


def test_load_distribution_roughly_even():
    ring = make_ring(["n1", "n2", "n3", "n4", "n5"], vnode_count=50)
    counts: dict[str, int] = {f"n{i}": 0 for i in range(1, 6)}
    for i in range(10_000):
        primary = ring.get_replicas(f"key-{i}", 1)[0]
        counts[primary] += 1
    # Each node should own between 10% and 30% of keys with 50 vnodes
    for count in counts.values():
        assert 500 < count < 3000


# ── add / remove nodes ───────────────────────────────────────────────────────

def test_add_node_increases_positions():
    ring = make_ring(["n1", "n2"], vnode_count=10)
    ring.add_node("n3")
    assert len(ring.positions()) == 30
    assert "n3" in ring.nodes


def test_remove_node_decreases_positions():
    ring = make_ring(["n1", "n2", "n3"], vnode_count=10)
    ring.remove_node("n2")
    assert len(ring.positions()) == 20
    assert "n2" not in ring.nodes


def test_remove_nonexistent_node_is_safe():
    ring = make_ring(["n1"])
    ring.remove_node("ghost")  # should not raise
    assert ring.nodes == {"n1"}


def test_adding_node_remaps_minority_of_keys():
    ring4 = make_ring(["n1", "n2", "n3", "n4"], vnode_count=50)
    ring5 = make_ring(["n1", "n2", "n3", "n4", "n5"], vnode_count=50)
    keys = [f"key-{i}" for i in range(5_000)]
    remapped = sum(
        ring4.get_replicas(k, 1)[0] != ring5.get_replicas(k, 1)[0]
        for k in keys
    )
    # Adding 1/5 node should remap roughly 1/5 of keys — allow generous range
    assert remapped < len(keys) * 0.5


def test_nodes_property_returns_all_physical_nodes():
    ring = make_ring(["n1", "n2", "n3"])
    assert ring.nodes == {"n1", "n2", "n3"}
