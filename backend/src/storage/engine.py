import hashlib
import time
from dataclasses import dataclass
from pathlib import Path

from storage.commit_log import CommitLog, LogEntry
from storage.mem_cache import MemCache, CacheEntry
from storage.sstable import SSTableWriter, SSTableReader


@dataclass
class StoredValue:
    key: str
    value: str | None
    timestamp: float
    vector_clock: dict[str, int]


class StorageEngine:
    def __init__(self, data_dir: Path, flush_threshold: float = 0.80, max_cache_items: int = 1_000) -> None:
        self._data_dir = data_dir
        self._sstable_dir = data_dir / "sstables"
        self._log = CommitLog(data_dir / "commit.log")
        self._cache = MemCache(max_items=max_cache_items, threshold=flush_threshold)
        self._sstable_dir.mkdir(parents=True, exist_ok=True)

    def put(self, key: str, value: str | None, vector_clock: dict[str, int]) -> None:
        existing = self.get(key)
        if existing and self._vc_after(existing.vector_clock, vector_clock):
            return  # reject: existing is strictly newer
        ts = time.time()
        self._log.append(LogEntry(key=key, value=value, timestamp=ts, vector_clock=vector_clock))
        self._cache.put(key, CacheEntry(value=value, timestamp=ts, vector_clock=vector_clock))
        if self._cache.is_above_threshold():
            self._flush()

    @staticmethod
    def _vc_after(a: dict[str, int], b: dict[str, int]) -> bool:
        """Returns True if a strictly dominates b (a is newer than b)."""
        all_nodes = set(a) | set(b)
        a_ahead = any(a.get(n, 0) > b.get(n, 0) for n in all_nodes)
        b_ahead = any(b.get(n, 0) > a.get(n, 0) for n in all_nodes)
        return a_ahead and not b_ahead

    def get(self, key: str) -> StoredValue | None:
        cached = self._cache.get(key)
        if cached is not None:
            return StoredValue(key=key, value=cached.value, timestamp=cached.timestamp, vector_clock=cached.vector_clock)

        for sst_path in sorted(self._sstable_dir.glob("*.sst"), reverse=True):
            entry = SSTableReader(sst_path).get(key)
            if entry is not None:
                return StoredValue(key=key, value=entry.value, timestamp=entry.timestamp, vector_clock=entry.vector_clock)

        return None

    def get_all_entries(self) -> dict[str, StoredValue]:
        merged: dict[str, StoredValue] = {}

        for sst_path in sorted(self._sstable_dir.glob("*.sst")):
            for entry in SSTableReader(sst_path).scan():
                existing = merged.get(entry.key)
                if existing is None or entry.timestamp > existing.timestamp:
                    merged[entry.key] = StoredValue(
                        key=entry.key, value=entry.value,
                        timestamp=entry.timestamp, vector_clock=entry.vector_clock,
                    )

        for key, cached in self._cache._data.items():
            existing = merged.get(key)
            if existing is None or cached.timestamp > existing.timestamp:
                merged[key] = StoredValue(
                    key=key, value=cached.value,
                    timestamp=cached.timestamp, vector_clock=cached.vector_clock,
                )

        return merged

    def scan_range(self, min_key: str, max_key: str) -> dict[str, StoredValue]:
        return {k: v for k, v in self.get_all_entries().items() if min_key <= k <= max_key}

    def build_merkle_tree(self) -> "MerkleTree":  # type: ignore[name-defined]
        from anti_entropy.merkle_tree import MerkleTree
        all_entries = self.get_all_entries()
        leaf_hashes = {
            k: hashlib.sha256(f"{k}\x00{v.value or ''}".encode()).hexdigest()
            for k, v in all_entries.items()
        }
        return MerkleTree(leaf_hashes)

    def _flush(self) -> None:
        data = self._cache.flush()
        if not data:
            return
        ts_ms = int(time.time() * 1_000)
        SSTableWriter(self._sstable_dir / f"{ts_ms:016d}.sst").write(data)
