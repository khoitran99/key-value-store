from __future__ import annotations

import asyncio
import logging

import httpx

from consistency.resolver import VersionedValue, resolve
from consistency.vector_clock import VectorClock
from gossip.membership import MembershipList, NodeStatus
from ring.hash_ring import HashRing
from storage.engine import StorageEngine

logger = logging.getLogger(__name__)


class Replicator:
    def __init__(
        self,
        self_id: str,
        membership: MembershipList,
        ring: HashRing,
        engine: StorageEngine,
        n: int,
        w: int,
        r: int,
    ) -> None:
        self._self_id = self_id
        self._membership = membership
        self._ring = ring
        self._engine = engine
        self._n = n
        self._w = w
        self._r = r

    def intended_replicas(self, key: str) -> list[str]:
        return self._ring.get_replicas(key, self._n)

    def healthy_replicas(self, key: str) -> list[str]:
        """Walk the ring clockwise, collect first N healthy nodes (sloppy quorum)."""
        all_ordered = self._ring.get_replicas(key, len(self._ring.nodes))
        healthy: list[str] = []
        for node_id in all_ordered:
            member = self._membership.get(node_id)
            if member and member.status == NodeStatus.ALIVE:
                healthy.append(node_id)
            if len(healthy) == self._n:
                break
        return healthy

    async def write(
        self,
        key: str,
        value: str | None,
        vector_clock: dict[str, int],
        hint_writer=None,
    ) -> bool:
        intended = self.intended_replicas(key)
        healthy = self.healthy_replicas(key)
        skipped = set(intended) - set(healthy)

        acks = 0
        tasks: list[asyncio.Task] = []

        async with httpx.AsyncClient(timeout=3.0) as client:
            for node_id in healthy:
                if node_id == self._self_id:
                    self._engine.put(key, value, vector_clock)
                    acks += 1
                else:
                    member = self._membership.get(node_id)
                    if member:
                        tasks.append(asyncio.create_task(
                            self._replicate(client, member.host, member.port, key, value, vector_clock)
                        ))

            results = await asyncio.gather(*tasks, return_exceptions=True)
            for r in results:
                if r is True:
                    acks += 1

        if hint_writer:
            for node_id in skipped:
                hint_writer.write_hint(node_id, key, value, vector_clock)

        return acks >= self._w

    async def read(self, key: str) -> VersionedValue | None:
        healthy = self.healthy_replicas(key)
        versions: list[VersionedValue] = []

        if self._self_id in healthy:
            local = self._engine.get(key)
            if local is not None:
                versions.append(VersionedValue(
                    value=local.value,
                    vector_clock=VectorClock.from_dict(local.vector_clock),
                    timestamp=local.timestamp,
                ))

        remote = [n for n in healthy if n != self._self_id]
        async with httpx.AsyncClient(timeout=3.0) as client:
            tasks = [asyncio.create_task(self._remote_read(client, nid, key)) for nid in remote]
            for r in await asyncio.gather(*tasks, return_exceptions=True):
                if isinstance(r, VersionedValue):
                    versions.append(r)

        if len(versions) < self._r:
            return None  # quorum not met

        winner = resolve(versions)

        # Read repair: push winner back to stale replicas asynchronously
        stale = [nid for nid in healthy if nid != self._self_id]
        if stale:
            asyncio.create_task(self._read_repair(stale, key, winner))

        return winner

    async def _replicate(self, client: httpx.AsyncClient, host: str, port: int,
                         key: str, value: str | None, vc: dict[str, int]) -> bool:
        try:
            resp = await client.post(
                f"http://{host}:{port}/internal/replicate",
                json={"key": key, "value": value, "vector_clock": vc},
            )
            return resp.status_code == 200
        except Exception:
            return False

    async def _remote_read(self, client: httpx.AsyncClient, node_id: str, key: str) -> VersionedValue | None:
        member = self._membership.get(node_id)
        if not member:
            return None
        try:
            resp = await client.get(f"http://{member.host}:{member.port}/internal/read", params={"key": key})
            if resp.status_code == 200:
                data = resp.json()
                if data:
                    return VersionedValue(
                        value=data["value"],
                        vector_clock=VectorClock.from_dict(data["vector_clock"]),
                        timestamp=data["timestamp"],
                    )
        except Exception:
            pass
        return None

    async def _read_repair(self, node_ids: list[str], key: str, winner: VersionedValue) -> None:
        async with httpx.AsyncClient(timeout=3.0) as client:
            for nid in node_ids:
                member = self._membership.get(nid)
                if member:
                    try:
                        await client.post(
                            f"http://{member.host}:{member.port}/internal/replicate",
                            json={"key": key, "value": winner.value, "vector_clock": winner.vector_clock.to_dict()},
                        )
                    except Exception:
                        pass
