from __future__ import annotations

from dataclasses import dataclass

from consistency.vector_clock import VectorClock, Ordering


@dataclass
class VersionedValue:
    value: str | None
    vector_clock: VectorClock
    timestamp: float  # wall-clock for LWW tie-breaking


def resolve(versions: list[VersionedValue]) -> VersionedValue:
    if not versions:
        raise ValueError("no versions to resolve")
    result = versions[0]
    for candidate in versions[1:]:
        ordering = result.vector_clock.compare(candidate.vector_clock)
        if ordering == Ordering.BEFORE:
            result = candidate
        elif ordering == Ordering.CONCURRENT:
            if candidate.timestamp > result.timestamp:
                result = candidate
        # AFTER: result is already newer
    return result
