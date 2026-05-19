from __future__ import annotations

import asyncio
import logging

import httpx

from anti_entropy.merkle_tree import MerkleTree
from gossip.membership import MembershipList
from ring.hash_ring import HashRing
from storage.engine import StorageEngine

logger = logging.getLogger(__name__)


class AntiEntropyService:
    def __init__(
        self,
        self_id: str,
        membership: MembershipList,
        ring: HashRing,
        engine: StorageEngine,
        n: int,
        interval_s: float = 30.0,
    ) -> None:
        self._self_id = self_id
        self._membership = membership
        self._ring = ring
        self._engine = engine
        self._n = n
        self._interval_s = interval_s
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="anti-entropy")

    def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def _run(self) -> None:
        while True:
            try:
                await asyncio.sleep(self._interval_s)
                await self._sync_with_peers()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("anti-entropy error: %s", exc)

    async def _sync_with_peers(self) -> None:
        local_tree = self._engine.build_merkle_tree()
        alive_peers = {m.node_id: m for m in self._membership.get_alive() if m.node_id != self._self_id}

        async with httpx.AsyncClient(timeout=10.0) as client:
            for node_id, peer in alive_peers.items():
                try:
                    resp = await client.get(f"http://{peer.host}:{peer.port}/internal/merkle-root")
                    if resp.status_code != 200:
                        continue
                    peer_root = resp.json()["root_hash"]
                    if peer_root == local_tree.root_hash:
                        continue
                    await self._push_data(client, node_id, peer.host, peer.port)
                except Exception as exc:
                    logger.debug("anti-entropy with %s failed: %s", node_id, exc)

    async def _push_data(self, client: httpx.AsyncClient, peer_node_id: str, host: str, port: int) -> None:
        for key, sv in self._engine.get_all_entries().items():
            if peer_node_id not in self._ring.get_replicas(key, self._n):
                continue  # peer is not a replica for this key — don't push
            try:
                await client.post(
                    f"http://{host}:{port}/internal/replicate",
                    json={"key": key, "value": sv.value, "vector_clock": sv.vector_clock},
                )
            except Exception:
                pass
