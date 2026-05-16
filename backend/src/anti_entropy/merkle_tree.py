from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass
class _Node:
    hash: str
    key_range: tuple[str, str] | None = None
    left: "_Node | None" = field(default=None, repr=False)
    right: "_Node | None" = field(default=None, repr=False)


class MerkleTree:
    """Binary Merkle tree built from {key: value_hash} pairs."""

    def __init__(self, leaf_hashes: dict[str, str]) -> None:
        self._root = self._build(sorted(leaf_hashes.items()))

    @property
    def root_hash(self) -> str:
        return self._root.hash if self._root else _sha256("")

    def find_divergent_ranges(self, other: MerkleTree) -> list[tuple[str, str]]:
        return self._diff(self._root, other._root)

    def _build(self, items: list[tuple[str, str]]) -> _Node | None:
        if not items:
            return None
        if len(items) == 1:
            key, val_hash = items[0]
            return _Node(hash=_sha256(key + val_hash), key_range=(key, key))
        mid = len(items) // 2
        left = self._build(items[:mid])
        right = self._build(items[mid:])
        combined = (left.hash if left else "") + (right.hash if right else "")
        return _Node(
            hash=_sha256(combined),
            key_range=(items[0][0], items[-1][0]),
            left=left,
            right=right,
        )

    def _diff(self, a: _Node | None, b: _Node | None) -> list[tuple[str, str]]:
        if a is None and b is None:
            return []
        if a is None:
            return [b.key_range] if b and b.key_range else []  # type: ignore[union-attr]
        if b is None:
            return [a.key_range] if a.key_range else []
        if a.hash == b.hash:
            return []
        if a.left is None and a.right is None:
            return [a.key_range] if a.key_range else []
        return self._diff(a.left, b.left) + self._diff(a.right, b.right)


def _sha256(data: str) -> str:
    return hashlib.sha256(data.encode()).hexdigest()
