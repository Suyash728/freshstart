"""Tests for deadline extraction into Google Calendar in Asia/Kolkata timezone (R10)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.actions.calendar import KOLKATA_TZ, create_calendar_deadline, parse_deadline
from app.db import get_conn


def test_create_calendar_deadline(isolated_env: Path) -> None:
    run_id = "run-cal-test"
    email_id = "wipro-offer-1"
    employer = "Wipro"
    future = datetime.now(KOLKATA_TZ) + timedelta(days=10)
    deadline_text = f"by {future.day} {future:%B %Y}, 17:00 IST"

    res = create_calendar_deadline(
        run_id=run_id,
        email_id=email_id,
        employer=employer,
        deadline_text=deadline_text,
    )

    assert res is not None
    assert "Wipro" in res["title"]
    # Scheduled at the real deadline in IST, not a fixed offset from today.
    due = datetime.fromisoformat(res["due_at"])
    assert (due.day, due.hour, due.minute) == (future.day, 17, 0)
    assert due.utcoffset() == timedelta(hours=5, minutes=30)

    with get_conn(isolated_env) as conn:
        ev_row = conn.execute(
            "SELECT * FROM timeline_events WHERE email_id = ?", (email_id,)
        ).fetchone()
        assert ev_row is not None
        assert "Wipro" in ev_row["title"]
        assert ev_row["due_at"] is not None

        # The event goes through the action allowlist like every other side effect.
        kinds = [
            r["kind"]
            for r in conn.execute(
                "SELECT kind FROM audit WHERE run_id = ? AND node = 'allowlist' ORDER BY id",
                (run_id,),
            )
        ]
        assert kinds == ["called", "received"]
        act = conn.execute(
            "SELECT action_type, status FROM actions WHERE run_id = ?", (run_id,)
        ).fetchone()
        assert act["action_type"] == "create_calendar_event"
        assert act["status"] == "applied"
    assert res["simulated"] is True  # fixture path never calls Google


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("accept by 5 December 2026, 17:00 IST", (2026, 12, 5, 17, 0)),
        ("before December 12, 2026", (2026, 12, 12, 23, 59)),
        ("by 3rd Jan 2027", (2027, 1, 3, 23, 59)),
    ],
)
def test_parse_deadline_formats(text: str, expected: tuple[int, ...]) -> None:
    d = parse_deadline(text)
    assert d is not None
    assert (d.year, d.month, d.day, d.hour, d.minute) == expected
    assert d.tzinfo is KOLKATA_TZ


def test_parse_deadline_relative_counts_from_received() -> None:
    received = datetime(2026, 10, 13, 14, 0, tzinfo=KOLKATA_TZ)
    d = parse_deadline("sign within 7 days of receipt of this email", received)
    assert d is not None and (d.month, d.day, d.hour, d.minute) == (10, 20, 23, 59)
    assert parse_deadline("reply within 48 hours", received) == received + timedelta(hours=48)


def test_parse_deadline_unparseable_returns_none() -> None:
    assert parse_deadline("within 7 days") is None  # relative but no received date
    assert parse_deadline("as soon as possible") is None


def test_unparseable_deadline_creates_no_event(isolated_env: Path) -> None:
    """Edge case: never invent a date for the calendar."""
    res = create_calendar_deadline(
        run_id="run-vague", email_id="vague", employer="Wipro", deadline_text="at the earliest"
    )
    assert res is None


def test_past_deadline_creates_no_event(isolated_env: Path) -> None:
    """Edge case: a deadline that already passed gets no reminder and no action row."""
    res = create_calendar_deadline(
        run_id="run-past",
        email_id="old-offer",
        employer="Wipro",
        deadline_text="by 30 October 2020",
    )
    assert res is None
    with get_conn(isolated_env) as conn:
        assert conn.execute("SELECT COUNT(*) FROM actions").fetchone()[0] == 0
