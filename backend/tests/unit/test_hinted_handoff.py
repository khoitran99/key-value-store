import json
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from replication.hinted_handoff import HintedHandoff


def make_handoff(tmp_path: Path) -> HintedHandoff:
    return HintedHandoff(tmp_path)


# ── write hints ───────────────────────────────────────────────────────────────

def test_write_hint_creates_file(tmp_path):
    hh = make_handoff(tmp_path)
    hh.write_hint("n2", "mykey", "myvalue", {"n1": 1})
    assert (tmp_path / "hints" / "n2").exists()
    files = list((tmp_path / "hints" / "n2").glob("*.json"))
    assert len(files) == 1


def test_write_hint_content(tmp_path):
    hh = make_handoff(tmp_path)
    hh.write_hint("n2", "k", "v", {"n1": 2})
    hint_file = next((tmp_path / "hints" / "n2").glob("*.json"))
    data = json.loads(hint_file.read_text())
    assert data["key"] == "k"
    assert data["value"] == "v"
    assert data["vector_clock"] == {"n1": 2}


def test_write_hint_tombstone(tmp_path):
    hh = make_handoff(tmp_path)
    hh.write_hint("n3", "dead-key", None, {})
    hint_file = next((tmp_path / "hints" / "n3").glob("*.json"))
    assert json.loads(hint_file.read_text())["value"] is None


def test_multiple_hints_per_target(tmp_path):
    hh = make_handoff(tmp_path)
    for i in range(5):
        hh.write_hint("n2", f"k{i}", f"v{i}", {})
    assert hh.pending_count("n2") == 5


# ── pending targets ───────────────────────────────────────────────────────────

def test_pending_targets_lists_all_targets(tmp_path):
    hh = make_handoff(tmp_path)
    hh.write_hint("n2", "k1", "v1", {})
    hh.write_hint("n3", "k2", "v2", {})
    assert set(hh.pending_targets()) == {"n2", "n3"}


def test_pending_count_zero_for_unknown_target(tmp_path):
    hh = make_handoff(tmp_path)
    assert hh.pending_count("n99") == 0


def test_all_pending_returns_counts(tmp_path):
    hh = make_handoff(tmp_path)
    hh.write_hint("n2", "a", "1", {})
    hh.write_hint("n2", "b", "2", {})
    hh.write_hint("n3", "c", "3", {})
    pending = hh.all_pending()
    assert pending["n2"] == 2
    assert pending["n3"] == 1


# ── delivery ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_deliver_sends_hints_and_deletes_files(tmp_path):
    hh = make_handoff(tmp_path)
    hh.write_hint("n2", "k", "v", {"n1": 1})

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_post = AsyncMock(return_value=mock_resp)

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.post = mock_post
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client_cls.return_value = mock_client

        delivered = await hh.deliver("n2", "localhost", 8002)

    assert delivered == 1
    assert hh.pending_count("n2") == 0


@pytest.mark.asyncio
async def test_deliver_keeps_file_on_failure(tmp_path):
    hh = make_handoff(tmp_path)
    hh.write_hint("n2", "k", "v", {})

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=Exception("connection refused"))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client_cls.return_value = mock_client

        delivered = await hh.deliver("n2", "localhost", 8002)

    assert delivered == 0
    assert hh.pending_count("n2") == 1


@pytest.mark.asyncio
async def test_deliver_no_op_for_empty_target(tmp_path):
    hh = make_handoff(tmp_path)
    delivered = await hh.deliver("n99", "localhost", 9999)
    assert delivered == 0
