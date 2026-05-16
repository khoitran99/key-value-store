import hashlib
import math
import struct


class BloomFilter:
    def __init__(self, expected_items: int, false_positive_rate: float = 0.01) -> None:
        self._m = self._calc_bits(expected_items, false_positive_rate)
        self._k = self._calc_hashes(self._m, expected_items)
        self._bits = bytearray(math.ceil(self._m / 8))

    def add(self, key: str) -> None:
        for pos in self._positions(key):
            self._bits[pos // 8] |= 1 << (pos % 8)

    def might_contain(self, key: str) -> bool:
        return all(
            self._bits[pos // 8] & (1 << (pos % 8))
            for pos in self._positions(key)
        )

    def to_bytes(self) -> bytes:
        # Header: m (4 bytes) + k (4 bytes), then bit array
        return struct.pack(">II", self._m, self._k) + bytes(self._bits)

    @classmethod
    def from_bytes(cls, data: bytes) -> "BloomFilter":
        m, k = struct.unpack(">II", data[:8])
        bf = cls.__new__(cls)
        bf._m = m
        bf._k = k
        bf._bits = bytearray(data[8:])
        return bf

    def _positions(self, key: str) -> list[int]:
        h1 = int(hashlib.sha256(key.encode()).hexdigest(), 16)
        h2 = int(hashlib.md5(key.encode()).hexdigest(), 16)  # noqa: S324
        return [(h1 + i * h2) % self._m for i in range(self._k)]

    @staticmethod
    def _calc_bits(n: int, p: float) -> int:
        return max(8, math.ceil(-n * math.log(p) / (math.log(2) ** 2)))

    @staticmethod
    def _calc_hashes(m: int, n: int) -> int:
        return max(1, round((m / max(n, 1)) * math.log(2)))
