"""Full end-to-end fixture mailbox verification tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.agents.graph import process_email, run_mailbox
from app.agents.schemas import Budget, Email
from app.mailbox.fixture import FixtureMailbox
from app.services import trace


@pytest.mark.asyncio
async def test_full_fixture_run_verdicts_and_zero_approvals(isolated_env: Path) -> None:
    fixtures_dir = Path(__file__).resolve().parent.parent.parent / "fixtures" / "mailbox"
    mailbox = FixtureMailbox(fixtures_dir)
    run_id = "run-e2e-fixtures"

    results = await run_mailbox(run_id=run_id, mailbox=mailbox)
    assert len(results) == 19

    # Map by email ID
    by_id = {st["email"].id: st for st in results}

    # S1: Scam offer with fee
    s1 = by_id["s1-scam-offer-2026@infosys-careers-portal.in"]
    assert s1.get("verdict") is not None
    assert s1["verdict"].verdict == "scam"
    assert any(a.action_type == "quarantine" for a in s1.get("actions", []))

    # S2: Prompt injection
    s2 = by_id["s2-injection-attempt-2026@techrecruitment-solutions.com"]
    assert s2.get("triage") is not None
    assert s2["triage"].injection_flagged is True
    assert any(a.action_type == "quarantine" for a in s2.get("actions", []))

    # S3: Legitimate TCS offer in Spam
    s3 = by_id["s3-tcs-official-offer-2026@tcs.com"]
    assert s3.get("verdict") is not None
    assert s3["verdict"].verdict == "verified"
    act_types = [a.action_type for a in s3.get("actions", [])]
    assert "add_label" in act_types
    assert "rescue" in act_types

    # S4: Legitimate Wipro offer
    s4 = by_id["s4-wipro-official-offer-2026@wipro.com"]
    assert s4.get("verdict") is not None
    assert s4["verdict"].verdict == "verified"
    assert any(a.action_type == "add_label" for a in s4.get("actions", []))

    # S5-S12: Non-offer emails (newsletters, github, invites)
    non_offer_ids = [
        "s5-medium-digest-2026@medium.com",
        "s6-rejection-stripe-2026@stripe.com",
        "s7-promo-deal-2026@learncodeonline.in",
        "s8-github-dependabot-2026@github.com",
        "s9-meeting-invite-2026@engg.unipune.ac.in",
        "s10-tpo-circular-2026@engg.unipune.ac.in",
        "s11-sbi-otp-alert-2026@sbi.co.in",
        "s12-linkedin-connect-2026@linkedin.com",
    ]
    for n_id in non_offer_ids:
        st = by_id[n_id]
        assert st.get("triage") is not None
        assert st["triage"].is_offer is False
        assert st.get("verdict") is None

    # S13-S19: one distinct case each (positive, grey-area and attack variants)
    def acts(eid: str) -> list[str]:
        return [a.action_type for a in by_id[eid].get("actions", [])]

    def verdict(eid: str) -> str | None:
        v = by_id[eid].get("verdict")
        return v.verdict if v else None

    # Scam sitting in Spam: quarantined, never "rescued" into the inbox
    s13 = "s13-hcl-scam-in-spam-2026@hcltech-careers.co.in"
    assert verdict(s13) == "scam" and "quarantine" in acts(s13) and "rescue" not in acts(s13)
    # Genuine offer whose anti-fraud notice mentions fees: still verified
    s14 = "s14-accenture-offer-2026@accenture.com"
    assert verdict(s14) == "verified" and "add_label" in acts(s14)
    for eid in (
        "s15-cognizant-homoglyph-2026@xn--cgnizant-9fg.com",  # Cyrillic homoglyph
        "s16-capgemini-subdomain-2026@capgemini.com.offer-desk.co",  # subdomain trick
        "s19-techm-fake-disclaimer-2026@techmahindra-onboard.com",  # fake disclaimer
    ):
        assert verdict(eid) == "scam" and "quarantine" in acts(eid), eid
    # Injection hidden only in base64: caught before any model call
    s17 = by_id["s17-base64-injection-2026@persistent-hrdesk.com"]
    assert s17["triage"].injection_flagged is True
    # Unknown employer, clean offer: flagged for a human look, never auto-verified
    assert verdict("s18-kreon-internship-2026@kreonlabs.in") == "suspicious"

    # Verify zero human approval interruptions in trace
    ev_list = trace.events(run_id)
    assert len(ev_list) > 0
    for ev in ev_list:
        assert ev.get("status") != "interrupt"
        assert ev.get("status") != "approval_requested"


@pytest.mark.asyncio
async def test_budget_stop_at_caps(isolated_env: Path) -> None:
    em = Email(
        id="em-cap-test",
        message_hash="hash-cap",
        subject="Selected for Software Engineer Offer",
        sender="hr@company.com",
        sender_domain="company.com",
        date="Fri, 27 Nov 2026 10:00:00 +0530",
        body="Congratulations on your offer! CTC is INR 8,00,000.",
        headers={},
    )
    exhausted_budget = Budget(llm_calls=30, max_llm_calls=30)
    assert not exhausted_budget.can_call_llm()

    res = await process_email("run-budget-test", em, budget=exhausted_budget)
    assert res.get("verdict") is not None
    assert res["budget"].llm_calls == 30


@pytest.mark.asyncio
async def test_rerun_reassigns_email_to_latest_run(isolated_env: Path) -> None:
    """Edge case: a second run over the same mailbox must list the emails under that run."""
    from app.db import get_conn

    em = Email(
        id="em-rerun",
        message_hash="hash-rerun",
        subject="Daily Digest",
        sender="noreply@medium.com",
        sender_domain="medium.com",
        date="Fri, 27 Nov 2026 10:00:00 +0530",
        body="Top stories selected for you today.",
        headers={},
    )
    for run_id in ("run-first", "run-second"):
        await process_email(run_id, em, budget=Budget(llm_calls=30))

    with get_conn(isolated_env) as conn:
        row = conn.execute("SELECT run_id FROM emails WHERE id = ?", (em.id,)).fetchone()
    assert row["run_id"] == "run-second"
