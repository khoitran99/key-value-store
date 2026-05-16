from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from enum import Enum


class NodeStatus(Enum):
    ALIVE = "alive"
    SUSPECTED = "suspected"
    DEAD = "dead"


@dataclass
class MemberEntry:
    node_id: str
    host: str
    port: int
    heartbeat: int = 0
    updated_at: float = field(default_factory=time.time)
    status: NodeStatus = NodeStatus.ALIVE

    def to_dict(self) -> dict:
        return {
            "node_id": self.node_id,
            "host": self.host,
            "port": self.port,
            "heartbeat": self.heartbeat,
            "updated_at": self.updated_at,
            "status": self.status.value,
        }

    @classmethod
    def from_dict(cls, d: dict) -> MemberEntry:
        d = dict(d)
        d["status"] = NodeStatus(d["status"])
        return cls(**d)


class MembershipList:
    def __init__(self, self_id: str, failure_timeout_s: float = 10.0) -> None:
        self._self_id = self_id
        self._failure_timeout_s = failure_timeout_s
        self._members: dict[str, MemberEntry] = {}

    def add_self(self, host: str, port: int) -> None:
        self._members[self._self_id] = MemberEntry(node_id=self._self_id, host=host, port=port)

    def add_seed(self, node_id: str, host: str, port: int) -> None:
        if node_id not in self._members:
            self._members[node_id] = MemberEntry(node_id=node_id, host=host, port=port)

    def increment_self(self) -> None:
        entry = self._members[self._self_id]
        entry.heartbeat += 1
        entry.updated_at = time.time()

    def merge(self, incoming: list[dict]) -> None:
        now = time.time()
        for raw in incoming:
            entry = MemberEntry.from_dict(raw)
            if entry.node_id == self._self_id:
                continue
            existing = self._members.get(entry.node_id)
            if existing is None or entry.heartbeat > existing.heartbeat:
                entry.updated_at = now
                if existing and existing.status == NodeStatus.SUSPECTED and entry.heartbeat > existing.heartbeat:
                    entry.status = NodeStatus.ALIVE
                self._members[entry.node_id] = entry

    def check_failures(self) -> None:
        now = time.time()
        for node_id, entry in self._members.items():
            if node_id == self._self_id:
                continue
            age = now - entry.updated_at
            if entry.status == NodeStatus.ALIVE and age > self._failure_timeout_s:
                entry.status = NodeStatus.SUSPECTED
            elif entry.status == NodeStatus.SUSPECTED and age > self._failure_timeout_s * 2:
                entry.status = NodeStatus.DEAD

    def mark_alive(self, node_id: str) -> None:
        if node_id in self._members:
            entry = self._members[node_id]
            entry.status = NodeStatus.ALIVE
            entry.updated_at = time.time()

    def get(self, node_id: str) -> MemberEntry | None:
        return self._members.get(node_id)

    def get_alive(self) -> list[MemberEntry]:
        return [e for e in self._members.values() if e.status == NodeStatus.ALIVE]

    def get_suspected_or_dead(self) -> list[MemberEntry]:
        return [e for e in self._members.values() if e.status in (NodeStatus.SUSPECTED, NodeStatus.DEAD)]

    def random_peers(self, n: int) -> list[MemberEntry]:
        candidates = [e for e in self._members.values() if e.node_id != self._self_id and e.status == NodeStatus.ALIVE]
        return random.sample(candidates, min(n, len(candidates)))

    def all_as_dicts(self) -> list[dict]:
        return [e.to_dict() for e in self._members.values()]

    def summary(self) -> dict:
        return {
            "total": len(self._members),
            "alive": sum(1 for e in self._members.values() if e.status == NodeStatus.ALIVE),
            "suspected": sum(1 for e in self._members.values() if e.status == NodeStatus.SUSPECTED),
            "dead": sum(1 for e in self._members.values() if e.status == NodeStatus.DEAD),
            "members": self.all_as_dicts(),
        }
