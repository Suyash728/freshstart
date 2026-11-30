"""Google Calendar integration for offer deadlines (Asia/Kolkata)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.config import get_settings
from app.db import get_conn

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


def _get_access_token() -> str | None:
    token_path = Path(get_settings().google_token_path).expanduser()
    if not token_path.exists():
        return None
    try:
        import json

        data = json.loads(token_path.read_text(encoding="utf-8"))
        return data.get("access_token") or data.get("token")
    except Exception:
        return None


_MONTHS = (
    "january|february|march|april|may|june|july|august|september|october|november|december|"
    "jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
)
_DMY = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTHS})\.?,?\s+(\d{{4}})", re.I)
_MDY = re.compile(rf"\b({_MONTHS})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})", re.I)
_TIME = re.compile(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b")
_WITHIN = re.compile(r"\bwithin\s+(\d{1,3})\s+(day|days|hour|hours)\b", re.I)


def parse_deadline(text: str, received: datetime | None = None) -> datetime | None:
    """Parse a deadline into an IST datetime.

    Absolute: '5 December 2026, 17:00 IST', 'December 5, 2026' (no time -> 23:59).
    Relative: 'within 7 days' counts from when the email was received.
    Unparseable -> None (never invent a date).
    """
    rel = _WITHIN.search(text)
    if rel and received is not None:
        n, unit = int(rel.group(1)), rel.group(2).lower()
        base = received.astimezone(KOLKATA_TZ)
        if unit.startswith("hour"):
            return base + timedelta(hours=n)
        return (base + timedelta(days=n)).replace(hour=23, minute=59, second=0, microsecond=0)
    m = _DMY.search(text)
    if m:
        day, month, year = m.group(1), m.group(2), m.group(3)
    else:
        m = _MDY.search(text)
        if not m:
            return None
        month, day, year = m.group(1), m.group(2), m.group(3)
    month_key = month.lower()[:3]
    try:
        base = datetime.strptime(f"{int(day)} {month_key} {year}", "%d %b %Y")
    except ValueError:
        return None
    t = _TIME.search(text[m.end() :])
    hour, minute = (int(t.group(1)), int(t.group(2))) if t else (23, 59)
    return base.replace(hour=hour, minute=minute, tzinfo=KOLKATA_TZ)


def insert_google_event(event: dict[str, Any]) -> dict[str, Any]:
    """POST one event to Google Calendar. Called only by the allowlist dispatcher."""
    token = _get_access_token()
    if not token:
        return {"action": "create_calendar_event", "simulated": True}
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        resp = httpx.post(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers=headers,
            json=event,
            timeout=5.0,
        )
        if resp.status_code == 200:
            return {"action": "create_calendar_event", "google_event_id": resp.json().get("id")}
        return {"action": "create_calendar_event", "error": f"http_{resp.status_code}"}
    except Exception as exc:
        return {"action": "create_calendar_event", "error": str(exc)}


def create_calendar_deadline(
    run_id: str,
    email_id: str,
    employer: str,
    deadline_text: str,
    due_datetime: datetime | None = None,
    *,
    received_at: str | None = None,
    live: bool = False,
) -> dict[str, Any] | None:
    """Create a calendar reminder for an offer deadline via the action allowlist.

    Returns None (and does nothing) when the deadline has already passed.
    """
    from app.actions.allowlist import execute_action  # local: allowlist imports this module

    now = datetime.now(KOLKATA_TZ)
    received: datetime | None = None
    if received_at:
        try:
            received = parsedate_to_datetime(received_at)
        except (TypeError, ValueError):
            received = None
    parsed = due_datetime or parse_deadline(deadline_text, received)
    if parsed is None:
        return None  # can't tell when it is: don't put a made-up date on the calendar
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=KOLKATA_TZ)
    if parsed <= now:
        return None  # deadline already passed: nothing useful to remind about
    event_start = parsed

    event_end = event_start + timedelta(hours=1)
    title = f"FreshStart: {employer} Offer Acceptance Deadline"
    description = f"Deadline extracted by FreshStart from email {email_id}: {deadline_text}"
    event_id = f"cal-{uuid.uuid4().hex[:8]}"

    action = execute_action(
        run_id=run_id,
        email_id=email_id,
        action_type="create_calendar_event",
        target=email_id,
        detail={
            "title": title,
            "due_at": event_start.isoformat(),
            "deadline_text": deadline_text,
            "event": {
                "summary": title,
                "description": description,
                "start": {"dateTime": event_start.isoformat(), "timeZone": "Asia/Kolkata"},
                "end": {"dateTime": event_end.isoformat(), "timeZone": "Asia/Kolkata"},
                "reminders": {
                    "useDefault": False,
                    "overrides": [{"method": "popup", "minutes": 24 * 60}],
                },
            },
        },
        live=live,
    )
    result = action.detail.get("result", {})
    google_event_id = result.get("google_event_id")
    simulated = google_event_id is None

    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO timeline_events ("
            "id, offer_id, email_id, title, due_at, calendar_event_id, completed) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                event_id,
                f"off-{employer.lower().replace(' ', '-')}",
                email_id,
                title,
                event_start.isoformat(),
                google_event_id or f"sim-{event_id}",
                0,
            ),
        )

    return {
        "event_id": event_id,
        "title": title,
        "due_at": event_start.isoformat(),
        "simulated": simulated,
    }
