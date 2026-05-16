from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Ordering(Enum):
    BEFORE = "before"       # self is strictly older than other
    AFTER = "after"         # self is strictly newer than other
    CONCURRENT = "concurrent"  # neither dominates — conflict


@dataclass
class VectorClock:
    versions: dict[str, int] = field(default_factory=dict)

    def increment(self, node_id: str) -> VectorClock:
        new = dict(self.versions)
        new[node_id] = new.get(node_id, 0) + 1
        return VectorClock(new)

    def merge(self, other: VectorClock) -> VectorClock:
        all_nodes = set(self.versions) | set(other.versions)
        return VectorClock({n: max(self.versions.get(n, 0), other.versions.get(n, 0)) for n in all_nodes})

    def compare(self, other: VectorClock) -> Ordering:
        all_nodes = set(self.versions) | set(other.versions)
        self_ahead = any(self.versions.get(n, 0) > other.versions.get(n, 0) for n in all_nodes)
        other_ahead = any(other.versions.get(n, 0) > self.versions.get(n, 0) for n in all_nodes)

        if self_ahead and not other_ahead:
            return Ordering.AFTER
        if other_ahead and not self_ahead:
            return Ordering.BEFORE
        return Ordering.CONCURRENT  # equal clocks or true conflict both handled by LWW

    def to_dict(self) -> dict[str, int]:
        return dict(self.versions)

    @classmethod
    def from_dict(cls, d: dict[str, int]) -> VectorClock:
        return cls(dict(d))
