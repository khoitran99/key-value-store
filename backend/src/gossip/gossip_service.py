from __future__ import annotations

import asyncio
import logging

import httpx

from gossip.membership import MembershipList

logger = logging.getLogger(__name__)
_FAN_OUT = 3


class GossipService:
    def __init__(self, membership: MembershipList, interval_s: float = 1.0) -> None:
        self._membership = membership
        self._interval_s = interval_s
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="gossip")

    def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def bootstrap(self, seeds: list[str]) -> None:
        """Push self to seed nodes so they learn we exist."""
        payload = {"sender_id": self._membership.self_id, "members": self._membership.all_as_dicts()}
        async with httpx.AsyncClient(timeout=2.0) as client:
            for seed in seeds:
                try:
                    host, port = seed.rsplit(":", 1)
                    await client.post(f"http://{host}:{port}/internal/gossip", json=payload)
                except Exception:
                    pass  # seeds may not be up yet

    async def _run(self) -> None:
        while True:
            try:
                await asyncio.sleep(self._interval_s)
                self._membership.increment_self()
                self._membership.check_failures()
                peers = self._membership.random_peers(_FAN_OUT)
                if peers:
                    payload = {"sender_id": self._membership.self_id, "members": self._membership.all_as_dicts()}
                    async with httpx.AsyncClient(timeout=2.0) as client:
                        for peer in peers:
                            try:
                                url = f"http://{peer.host}:{peer.port}/internal/gossip"
                                await client.post(url, json=payload)
                            except Exception:
                                pass
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("gossip cycle error: %s", exc)
