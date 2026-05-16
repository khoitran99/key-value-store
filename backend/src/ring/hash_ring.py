import hashlib
from dataclasses import dataclass, field

NodeId = str


@dataclass
class HashRing:
    vnode_count: int = 10
    _ring: dict[int, NodeId] = field(default_factory=dict, repr=False)
    _sorted_keys: list[int] = field(default_factory=list, repr=False)

    def add_node(self, node_id: NodeId) -> None:
        for i in range(self.vnode_count):
            pos = self._hash(f"{node_id}#{i}")
            self._ring[pos] = node_id
        self._sorted_keys = sorted(self._ring)

    def remove_node(self, node_id: NodeId) -> None:
        for i in range(self.vnode_count):
            pos = self._hash(f"{node_id}#{i}")
            self._ring.pop(pos, None)
        self._sorted_keys = sorted(self._ring)

    def get_replicas(self, key: str, n: int) -> list[NodeId]:
        if not self._ring:
            return []
        start = self._bisect(self._hash(key))
        replicas: list[NodeId] = []
        seen: set[NodeId] = set()
        total = len(self._sorted_keys)
        for i in range(total):
            node = self._ring[self._sorted_keys[(start + i) % total]]
            if node not in seen:
                seen.add(node)
                replicas.append(node)
            if len(replicas) == n:
                break
        return replicas

    @property
    def nodes(self) -> set[NodeId]:
        return set(self._ring.values())

    def positions(self) -> dict[int, NodeId]:
        return dict(self._ring)

    def _bisect(self, h: int) -> int:
        lo, hi = 0, len(self._sorted_keys)
        while lo < hi:
            mid = (lo + hi) // 2
            if self._sorted_keys[mid] < h:
                lo = mid + 1
            else:
                hi = mid
        return lo % len(self._sorted_keys)

    @staticmethod
    def _hash(key: str) -> int:
        return int(hashlib.sha256(key.encode()).hexdigest(), 16)
