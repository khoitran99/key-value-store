import pytest
from consistency.vector_clock import VectorClock, Ordering
from consistency.resolver import VersionedValue, resolve


# ── VectorClock ──────────────────────────────────────────────────────────────

def test_increment_adds_node():
    vc = VectorClock()
    vc2 = vc.increment("n1")
    assert vc2.versions == {"n1": 1}
    assert vc.versions == {}  # immutable


def test_increment_same_node_increments():
    vc = VectorClock({"n1": 2}).increment("n1")
    assert vc.versions["n1"] == 3


def test_merge_takes_max_per_node():
    a = VectorClock({"n1": 3, "n2": 1})
    b = VectorClock({"n1": 1, "n2": 5, "n3": 2})
    merged = a.merge(b)
    assert merged.versions == {"n1": 3, "n2": 5, "n3": 2}


def test_compare_after():
    old = VectorClock({"n1": 1})
    new = VectorClock({"n1": 2})
    assert new.compare(old) == Ordering.AFTER


def test_compare_before():
    old = VectorClock({"n1": 1})
    new = VectorClock({"n1": 2})
    assert old.compare(new) == Ordering.BEFORE


def test_compare_concurrent():
    a = VectorClock({"n1": 2, "n2": 1})
    b = VectorClock({"n1": 1, "n2": 2})
    assert a.compare(b) == Ordering.CONCURRENT
    assert b.compare(a) == Ordering.CONCURRENT


def test_compare_equal_is_concurrent():
    vc = VectorClock({"n1": 1, "n2": 1})
    assert vc.compare(VectorClock({"n1": 1, "n2": 1})) == Ordering.CONCURRENT


def test_compare_disjoint_nodes_is_concurrent():
    a = VectorClock({"n1": 1})
    b = VectorClock({"n2": 1})
    assert a.compare(b) == Ordering.CONCURRENT


def test_serialise_roundtrip():
    vc = VectorClock({"n1": 3, "n2": 7})
    assert VectorClock.from_dict(vc.to_dict()).versions == vc.versions


# ── LWW Resolver ─────────────────────────────────────────────────────────────

def _v(value: str, vc: dict, ts: float) -> VersionedValue:
    return VersionedValue(value=value, vector_clock=VectorClock(vc), timestamp=ts)


def test_resolve_single_version():
    v = _v("hello", {"n1": 1}, 1.0)
    assert resolve([v]).value == "hello"


def test_resolve_picks_causally_newer():
    old = _v("old", {"n1": 1}, 1.0)
    new = _v("new", {"n1": 2}, 2.0)
    assert resolve([old, new]).value == "new"
    assert resolve([new, old]).value == "new"


def test_resolve_concurrent_uses_lww():
    a = _v("a", {"n1": 2, "n2": 1}, ts=1.0)
    b = _v("b", {"n1": 1, "n2": 2}, ts=2.0)
    assert resolve([a, b]).value == "b"  # b has higher timestamp


def test_resolve_concurrent_lww_other_direction():
    a = _v("a", {"n1": 2, "n2": 1}, ts=5.0)
    b = _v("b", {"n1": 1, "n2": 2}, ts=1.0)
    assert resolve([a, b]).value == "a"


def test_resolve_empty_raises():
    with pytest.raises(ValueError):
        resolve([])


def test_resolve_tombstone_wins_if_newer():
    alive = _v("data", {"n1": 1}, ts=1.0)
    tombstone = _v(None, {"n1": 2}, ts=2.0)
    assert resolve([alive, tombstone]).value is None


def test_resolve_multiple_concurrent_picks_highest_ts():
    versions = [_v(f"v{i}", {"n1": 1}, ts=float(i)) for i in range(5)]
    assert resolve(versions).value == "v4"
