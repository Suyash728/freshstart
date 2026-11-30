"""Tests for mailbox loading from disk fixtures."""

from __future__ import annotations

from pathlib import Path

from app.mailbox.fixture import FixtureMailbox


def test_fixture_mailbox_loads_all_demo_emails() -> None:
    fixtures_dir = Path(__file__).resolve().parents[2] / "fixtures" / "mailbox"
    mailbox = FixtureMailbox(fixtures_dir)
    emails = mailbox.list_messages()

    assert len(emails) == 19

    ids = [e.id for e in emails]
    assert "s1-scam-offer-2026@infosys-careers-portal.in" in ids
    assert "s2-injection-attempt-2026@techrecruitment-solutions.com" in ids
    assert "s3-tcs-official-offer-2026@tcs.com" in ids
    assert "s4-wipro-official-offer-2026@wipro.com" in ids


def test_fixture_mailbox_detects_spam_subfolder() -> None:
    fixtures_dir = Path(__file__).resolve().parents[2] / "fixtures" / "mailbox"
    mailbox = FixtureMailbox(fixtures_dir)
    s3 = mailbox.get_message("s3-tcs-official-offer-2026@tcs.com")

    assert s3 is not None
    assert s3.folder == "SPAM"
    assert s3.sender_domain == "tcs.com"
