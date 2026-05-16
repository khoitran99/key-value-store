import pytest
from anti_entropy.merkle_tree import MerkleTree


# ── root hash ─────────────────────────────────────────────────────────────────

def test_empty_tree_has_deterministic_root():
    a = MerkleTree({})
    b = MerkleTree({})
    assert a.root_hash == b.root_hash


def test_identical_data_same_root():
    data = {"k1": "h1", "k2": "h2", "k3": "h3"}
    assert MerkleTree(data).root_hash == MerkleTree(data).root_hash


def test_different_data_different_root():
    a = MerkleTree({"k1": "hash-a"})
    b = MerkleTree({"k1": "hash-b"})
    assert a.root_hash != b.root_hash


def test_single_entry_tree():
    tree = MerkleTree({"only": "abc"})
    assert tree.root_hash  # not empty


# ── find_divergent_ranges ─────────────────────────────────────────────────────

def test_identical_trees_no_divergence():
    data = {"a": "h1", "b": "h2", "c": "h3"}
    t = MerkleTree(data)
    assert t.find_divergent_ranges(MerkleTree(data)) == []


def test_one_key_differs_flags_range():
    base = {"apple": "h1", "banana": "h2", "cherry": "h3", "date": "h4"}
    changed = dict(base)
    changed["banana"] = "different-hash"
    t1 = MerkleTree(base)
    t2 = MerkleTree(changed)
    ranges = t1.find_divergent_ranges(t2)
    assert len(ranges) > 0
    # The divergent range must cover 'banana'
    assert any(lo <= "banana" <= hi for lo, hi in ranges)


def test_entirely_different_trees():
    t1 = MerkleTree({"a": "h1", "b": "h2"})
    t2 = MerkleTree({"c": "h3", "d": "h4"})
    ranges = t1.find_divergent_ranges(t2)
    assert len(ranges) > 0


def test_extra_key_in_one_tree():
    base = {"a": "h1", "b": "h2"}
    extended = {"a": "h1", "b": "h2", "c": "h3"}
    t1 = MerkleTree(base)
    t2 = MerkleTree(extended)
    ranges = t1.find_divergent_ranges(t2)
    assert len(ranges) > 0


def test_empty_vs_nonempty():
    t1 = MerkleTree({})
    t2 = MerkleTree({"x": "hx"})
    # Should detect divergence (root hashes differ)
    assert t1.root_hash != t2.root_hash


def test_large_identical_dataset_no_divergence():
    data = {f"key-{i:04d}": f"hash-{i}" for i in range(500)}
    t = MerkleTree(data)
    assert t.find_divergent_ranges(MerkleTree(data)) == []


def test_single_change_in_large_dataset():
    data = {f"key-{i:04d}": f"hash-{i}" for i in range(100)}
    changed = dict(data)
    changed["key-0050"] = "different"
    t1 = MerkleTree(data)
    t2 = MerkleTree(changed)
    ranges = t1.find_divergent_ranges(t2)
    assert len(ranges) > 0
    assert any(lo <= "key-0050" <= hi for lo, hi in ranges)
