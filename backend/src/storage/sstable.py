import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from storage.bloom_filter import BloomFilter
from storage.mem_cache import CacheEntry


@dataclass
class SSTableEntry:
    key: str
    value: str | None
    timestamp: float
    vector_clock: dict[str, int]


class SSTableWriter:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._bloom_path = path.with_suffix(".bloom")

    def write(self, entries: dict[str, CacheEntry]) -> None:
        sorted_items = sorted(entries.items())
        bf = BloomFilter(expected_items=max(1, len(sorted_items)))

        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("w") as f:
            for key, entry in sorted_items:
                bf.add(key)
                row = {
                    "key": key,
                    "value": entry.value,
                    "timestamp": entry.timestamp,
                    "vector_clock": entry.vector_clock,
                }
                f.write(json.dumps(row) + "\n")

        self._bloom_path.write_bytes(bf.to_bytes())


class SSTableReader:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._bloom_path = path.with_suffix(".bloom")
        self._bloom: BloomFilter | None = None

    def might_contain(self, key: str) -> bool:
        if not self._bloom_path.exists():
            return True
        if self._bloom is None:
            self._bloom = BloomFilter.from_bytes(self._bloom_path.read_bytes())
        return self._bloom.might_contain(key)

    def get(self, key: str) -> SSTableEntry | None:
        if not self.might_contain(key):
            return None
        for entry in self._scan():
            if entry.key == key:
                return entry
            if entry.key > key:
                break  # sorted — key cannot appear later
        return None

    def scan(self) -> Iterator[SSTableEntry]:
        yield from self._scan()

    def _scan(self) -> Iterator[SSTableEntry]:
        if not self._path.exists():
            return
        with self._path.open() as f:
            for line in f:
                line = line.strip()
                if line:
                    yield SSTableEntry(**json.loads(line))
