import time
import pytest
from pathlib import Path

from storage.commit_log import CommitLog, LogEntry
from storage.mem_cache import MemCache, CacheEntry
from storage.bloom_filter import BloomFilter
from storage.sstable import SSTableWriter, SSTableReader
from storage.engine import StorageEngine


# ── CommitLog ────────────────────────────────────────────────────────────────

def test_commit_log_append_and_read(tmp_path):
    log = CommitLog(tmp_path / "commit.log")
    entry = LogEntry(key="k1", value="v1", timestamp=1.0, vector_clock={"n1": 1})
    log.append(entry)
    entries = log.read_all()
    assert len(entries) == 1
    assert entries[0].key == "k1"
    assert entries[0].value == "v1"
    assert entries[0].vector_clock == {"n1": 1}


def test_commit_log_multiple_entries(tmp_path):
    log = CommitLog(tmp_path / "commit.log")
    for i in range(5):
        log.append(LogEntry(key=f"k{i}", value=f"v{i}", timestamp=float(i), vector_clock={}))
    assert len(log.read_all()) == 5


def test_commit_log_empty_when_missing(tmp_path):
    log = CommitLog(tmp_path / "nonexistent.log")
    assert log.read_all() == []


def test_commit_log_tombstone(tmp_path):
    log = CommitLog(tmp_path / "commit.log")
    log.append(LogEntry(key="k", value=None, timestamp=1.0, vector_clock={}))
    assert log.read_all()[0].value is None


# ── MemCache ─────────────────────────────────────────────────────────────────

def make_entry(value: str = "v") -> CacheEntry:
    return CacheEntry(value=value, timestamp=time.time(), vector_clock={})


def test_cache_put_and_get():
    cache = MemCache()
    cache.put("k", make_entry("hello"))
    assert cache.get("k").value == "hello"


def test_cache_returns_none_for_missing_key():
    assert MemCache().get("missing") is None


def test_cache_threshold_triggers():
    cache = MemCache(max_items=10, threshold=0.80)
    for i in range(7):
        cache.put(f"k{i}", make_entry())
    assert not cache.is_above_threshold()
    cache.put("k8", make_entry())
    assert cache.is_above_threshold()


def test_cache_flush_clears_data():
    cache = MemCache()
    cache.put("a", make_entry("1"))
    cache.put("b", make_entry("2"))
    flushed = cache.flush()
    assert len(flushed) == 2
    assert len(cache) == 0


# ── BloomFilter ───────────────────────────────────────────────────────────────

def test_bloom_added_key_always_found():
    bf = BloomFilter(expected_items=100)
    for key in ["apple", "banana", "cherry"]:
        bf.add(key)
        assert bf.might_contain(key)


def test_bloom_false_positive_rate_within_bounds():
    bf = BloomFilter(expected_items=1000, false_positive_rate=0.01)
    for i in range(1000):
        bf.add(f"key-{i}")
    false_positives = sum(
        bf.might_contain(f"other-{i}") for i in range(10_000)
    )
    assert false_positives / 10_000 < 0.05  # generous bound (target 1%)


def test_bloom_serialise_roundtrip():
    bf = BloomFilter(expected_items=50)
    for k in ["x", "y", "z"]:
        bf.add(k)
    restored = BloomFilter.from_bytes(bf.to_bytes())
    for k in ["x", "y", "z"]:
        assert restored.might_contain(k)


# ── SSTable ───────────────────────────────────────────────────────────────────

def test_sstable_write_and_read(tmp_path):
    path = tmp_path / "data.sst"
    entries = {
        "b": CacheEntry(value="B", timestamp=2.0, vector_clock={"n1": 1}),
        "a": CacheEntry(value="A", timestamp=1.0, vector_clock={"n1": 1}),
    }
    SSTableWriter(path).write(entries)
    reader = SSTableReader(path)
    assert reader.get("a").value == "A"
    assert reader.get("b").value == "B"
    assert reader.get("c") is None


def test_sstable_bloom_filter_skips_missing_key(tmp_path):
    path = tmp_path / "data.sst"
    SSTableWriter(path).write({"hello": CacheEntry(value="world", timestamp=1.0, vector_clock={})})
    reader = SSTableReader(path)
    # Bloom filter should say 'definitely not' for unknown key
    # (tiny risk of false positive, but functionally it should return None)
    result = reader.get("zzz-not-here-at-all-xxxxxx")
    assert result is None


def test_sstable_entries_sorted(tmp_path):
    path = tmp_path / "data.sst"
    SSTableWriter(path).write({
        "c": CacheEntry(value="C", timestamp=1.0, vector_clock={}),
        "a": CacheEntry(value="A", timestamp=1.0, vector_clock={}),
        "b": CacheEntry(value="B", timestamp=1.0, vector_clock={}),
    })
    keys = [e.key for e in SSTableReader(path).scan()]
    assert keys == sorted(keys)


# ── StorageEngine ─────────────────────────────────────────────────────────────

def test_engine_put_and_get(tmp_path):
    engine = StorageEngine(tmp_path)
    engine.put("hello", "world", {"n1": 1})
    result = engine.get("hello")
    assert result is not None
    assert result.value == "world"
    assert result.vector_clock == {"n1": 1}


def test_engine_get_missing_key(tmp_path):
    assert StorageEngine(tmp_path).get("missing") is None


def test_engine_cache_flush_to_sstable(tmp_path):
    engine = StorageEngine(tmp_path, max_cache_items=5, flush_threshold=0.80)
    for i in range(5):
        engine.put(f"k{i}", f"v{i}", {})
    # After 4 items (80% of 5), flush should have happened
    sstables = list((tmp_path / "sstables").glob("*.sst"))
    assert len(sstables) >= 1


def test_engine_reads_from_sstable_after_flush(tmp_path):
    engine = StorageEngine(tmp_path, max_cache_items=5, flush_threshold=0.80)
    engine.put("persistent", "value", {"n1": 1})
    engine._flush()  # force flush
    # Create fresh engine to simulate restart (cold cache)
    engine2 = StorageEngine(tmp_path, max_cache_items=5, flush_threshold=0.80)
    result = engine2.get("persistent")
    assert result is not None
    assert result.value == "value"


def test_engine_tombstone_put(tmp_path):
    engine = StorageEngine(tmp_path)
    engine.put("k", "v", {})
    engine.put("k", None, {"n1": 2})
    result = engine.get("k")
    assert result.value is None


def test_engine_get_all_entries(tmp_path):
    engine = StorageEngine(tmp_path)
    engine.put("a", "1", {})
    engine.put("b", "2", {})
    all_entries = engine.get_all_entries()
    assert set(all_entries.keys()) == {"a", "b"}


def test_engine_scan_range(tmp_path):
    engine = StorageEngine(tmp_path)
    for k in ["apple", "banana", "cherry", "date"]:
        engine.put(k, k.upper(), {})
    result = engine.scan_range("banana", "cherry")
    assert set(result.keys()) == {"banana", "cherry"}
