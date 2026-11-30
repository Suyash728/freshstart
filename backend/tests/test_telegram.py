"""Telegram: owner notifications via the allowlist, and /stop as a kill trigger."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.actions import telegram
from app.actions.allowlist import execute_action
from app.config import get_settings
from app.db import get_conn
from app.services import killswitch

OWNER = "-5362017099"


@pytest.fixture()
def tg(monkeypatch: pytest.MonkeyPatch, isolated_env: Path) -> list[dict]:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:test")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", OWNER)
    get_settings.cache_clear()
    sent: list[dict] = []

    def fake_post(url: str, data: dict, timeout: float):
        sent.append({"url": url, **data})
        return httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", url))

    monkeypatch.setattr(telegram.httpx, "post", fake_post)
    return sent


def _update(chat_id: str, text: str) -> dict:
    return {"update_id": 1, "message": {"chat": {"id": int(chat_id)}, "text": text}}


def test_notify_self_goes_through_allowlist_and_masks_pii(tg: list[dict], isolated_env: Path):
    act = execute_action(
        "run-n",
        "run-digest",
        "notify_self",
        "owner",
        {"text": "Pay to scam.upi@ybl now, PAN ABCDE1234F"},
        live=True,
    )
    assert act.status == "applied" and act.detail["result"] == {
        "action": "notify_self",
        "sent": True,
    }
    assert tg[0]["chat_id"] == OWNER and "sendMessage" in tg[0]["url"]
    assert "scam.upi@ybl" not in tg[0]["text"] and "ABCDE1234F" not in tg[0]["text"]
    with get_conn(isolated_env) as conn:
        kinds = [r[0] for r in conn.execute("SELECT kind FROM audit WHERE run_id='run-n'")]
    assert kinds == ["called", "received"]


def test_notify_self_is_simulated_without_a_bot(isolated_env: Path):
    act = execute_action("run-s", "run-digest", "notify_self", "owner", {"text": "hi"}, live=True)
    assert act.detail["result"]["simulated"] is True


@pytest.mark.asyncio
async def test_stop_from_owner_halts_and_returns_rearm_token(tg: list[dict], isolated_env: Path):
    from app.main import perform_kill

    reply = await telegram.handle_update(_update(OWNER, "/stop@freshstart_tg_bot"), perform_kill)
    assert reply is not None and reply.startswith("Stopped.")
    assert killswitch.is_locked()
    token = reply.rsplit(" ", 1)[-1]
    assert killswitch.rearm(token) is True
    with get_conn(isolated_env) as conn:
        row = conn.execute("SELECT payload_json FROM audit WHERE kind = 'stopped'").fetchone()
    assert '"source": "telegram"' in row[0]


@pytest.mark.asyncio
async def test_stop_from_any_other_chat_is_ignored(tg: list[dict], isolated_env: Path):
    """Edge case: a stranger who finds the bot cannot stop (or control) the agent."""
    called: list[str] = []

    async def on_stop(source: str) -> str:
        called.append(source)
        return "t"

    assert await telegram.handle_update(_update("424242", "/stop"), on_stop) is None
    assert called == [] and not killswitch.is_locked()


def test_run_sends_digest_to_owner(tg: list[dict], isolated_env: Path, client: TestClient):
    import asyncio

    from app.agents.graph import run_mailbox
    from app.mailbox.fixture import FixtureMailbox

    fixtures = Path(__file__).resolve().parents[2] / "fixtures" / "mailbox"
    asyncio.run(run_mailbox("run-digest-test", FixtureMailbox(fixtures)))
    digest = tg[-1]["text"]
    assert "FreshStart checked 19 emails" in digest
    assert "Quarantined: 7 fake offers" in digest and "Rescued from Spam: 1" in digest
    assert "Nothing was sent or deleted" in digest
    assert "Accenture: 15 Dec, 6:00 PM IST" in digest
