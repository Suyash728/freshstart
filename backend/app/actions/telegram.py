"""Telegram: notify the owner (allowlisted notify_self) and accept /stop as a kill trigger.

Only the configured owner chat is ever messaged or listened to. Messages from any
other chat are ignored. Nothing here can reach an email sender.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from app.config import get_settings, mask

log = logging.getLogger(__name__)
API = "https://api.telegram.org/bot{token}/{method}"


def configured() -> bool:
    s = get_settings()
    return bool(s.telegram_bot_token.strip() and s.telegram_chat_id.strip())


def send_message(text: str) -> dict[str, Any]:
    """Send one message to the owner chat. Called only by the allowlist dispatcher."""
    s = get_settings()
    if not configured():
        return {"action": "notify_self", "simulated": True}
    try:
        resp = httpx.post(
            API.format(token=s.telegram_bot_token.strip(), method="sendMessage"),
            data={"chat_id": s.telegram_chat_id.strip(), "text": mask(text)[:4000]},
            timeout=5.0,
        )
        if resp.status_code == 200 and resp.json().get("ok"):
            return {"action": "notify_self", "sent": True}
        return {"action": "notify_self", "error": f"http_{resp.status_code}"}
    except (httpx.HTTPError, ValueError) as exc:
        return {"action": "notify_self", "error": type(exc).__name__}


def run_digest(run_id: str, counts: dict[str, int], deadlines: list[str]) -> str:
    """Plain-language summary of one run for the owner's phone."""
    lines = [
        f"FreshStart checked {counts.get('total', 0)} emails (run {run_id}).",
        f"Quarantined: {counts.get('quarantined', 0)} fake offers",
        f"Rescued from Spam: {counts.get('rescued', 0)}",
        f"Verified offers: {counts.get('verified', 0)}",
        f"Needs a look: {counts.get('review', 0)}",
    ]
    if deadlines:
        lines.append("Upcoming deadlines:")
        lines.extend(f"- {d}" for d in deadlines[:5])
    lines.append("Nothing was sent or deleted. Send /stop to halt the agent.")
    return "\n".join(lines)


StopHandler = Callable[[str], Awaitable[str]]


async def handle_update(update: dict[str, Any], on_stop: StopHandler) -> str | None:
    """React to one Telegram update. Returns the reply text, or None to ignore it."""
    msg = update.get("message") or update.get("edited_message") or {}
    chat_id = str((msg.get("chat") or {}).get("id", ""))
    if chat_id != get_settings().telegram_chat_id.strip():
        return None  # never act on messages from anyone but the owner chat
    text = str(msg.get("text") or "").strip().lower()
    command = text.split()[0].split("@")[0] if text else ""
    if command == "/stop":
        token = await on_stop("telegram")
        return (
            "Stopped. Every run is halted and new runs are refused.\n"
            f"Re-arm when ready: POST /kill/rearm with token {token}"
        )
    if command in ("/start", "/help", "/status"):
        return "FreshStart is listening. Send /stop to halt the agent immediately."
    return None


async def poll_for_stop(on_stop: StopHandler) -> None:
    """Long-poll Telegram for owner commands until cancelled (runs inside the API)."""
    s = get_settings()
    token = s.telegram_bot_token.strip()
    offset = 0
    async with httpx.AsyncClient(timeout=35.0) as client:
        while True:
            try:
                resp = await client.get(
                    API.format(token=token, method="getUpdates"),
                    params={"timeout": 25, "offset": offset, "allowed_updates": '["message"]'},
                )
                for update in resp.json().get("result", []):
                    offset = max(offset, int(update["update_id"]) + 1)
                    reply = await handle_update(update, on_stop)
                    if reply:
                        await client.post(
                            API.format(token=token, method="sendMessage"),
                            data={"chat_id": s.telegram_chat_id.strip(), "text": reply},
                        )
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # network blips must never kill the API
                log.warning("telegram poll failed: %s", type(exc).__name__)
                await asyncio.sleep(5)
