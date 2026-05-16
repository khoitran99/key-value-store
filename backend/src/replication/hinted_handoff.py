from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)


class HintedHandoff:
    def __init__(self, data_dir: Path) -> None:
        self._hints_dir = data_dir / "hints"
        self._hints_dir.mkdir(parents=True, exist_ok=True)

    def write_hint(self, target_node_id: str, key: str, value: str | None, vector_clock: dict) -> None:
        target_dir = self._hints_dir / target_node_id
        target_dir.mkdir(exist_ok=True)
        hint = {"key": key, "value": value, "vector_clock": vector_clock}
        (target_dir / f"{uuid.uuid4()}.json").write_text(json.dumps(hint))
        logger.debug("hint written for %s key=%s", target_node_id, key)

    def pending_targets(self) -> list[str]:
        return [
            d.name for d in self._hints_dir.iterdir()
            if d.is_dir() and any(d.glob("*.json"))
        ]

    def pending_count(self, target_node_id: str) -> int:
        target_dir = self._hints_dir / target_node_id
        return len(list(target_dir.glob("*.json"))) if target_dir.exists() else 0

    def all_pending(self) -> dict[str, int]:
        return {t: self.pending_count(t) for t in self.pending_targets()}

    async def deliver(self, target_node_id: str, host: str, port: int) -> int:
        target_dir = self._hints_dir / target_node_id
        if not target_dir.exists():
            return 0
        delivered = 0
        async with httpx.AsyncClient(timeout=5.0) as client:
            for hint_file in list(target_dir.glob("*.json")):
                hint = json.loads(hint_file.read_text())
                try:
                    resp = await client.post(
                        f"http://{host}:{port}/internal/replicate",
                        json={"key": hint["key"], "value": hint["value"], "vector_clock": hint["vector_clock"]},
                    )
                    if resp.status_code == 200:
                        hint_file.unlink()
                        delivered += 1
                except Exception:
                    pass
        logger.info("delivered %d hints to %s", delivered, target_node_id)
        return delivered
