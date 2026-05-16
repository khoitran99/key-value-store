from dataclasses import dataclass


@dataclass
class CacheEntry:
    value: str | None
    timestamp: float
    vector_clock: dict[str, int]


class MemCache:
    def __init__(self, max_items: int = 1_000, threshold: float = 0.80) -> None:
        self._data: dict[str, CacheEntry] = {}
        self._max_items = max_items
        self._threshold = threshold

    def put(self, key: str, entry: CacheEntry) -> None:
        self._data[key] = entry

    def get(self, key: str) -> CacheEntry | None:
        return self._data.get(key)

    def is_above_threshold(self) -> bool:
        return len(self._data) >= int(self._max_items * self._threshold)

    def flush(self) -> dict[str, CacheEntry]:
        snapshot = dict(self._data)
        self._data.clear()
        return snapshot

    def __len__(self) -> int:
        return len(self._data)
