"""Tests for the 5 verification checks: auth, domain age, lookalike, money, and official source."""

from __future__ import annotations

import pytest

from app.agents.nodes.verify import (
    check_auth_results,
    check_domain_age,
    check_lookalike,
    check_money_request,
    check_official_source,
    run_all_checks,
)
from app.agents.schemas import Email
from app.services import rdap


def _sample_email(
    sender: str = "HR <careers@infosys.com>",
    subject: str = "Offer Letter",
    body: str = "Congratulations! Offer enclosed.",
    headers: dict[str, str] | None = None,
) -> Email:
    sender_domain = sender.split("@")[-1].replace(">", "").strip()
    return Email(
        id="test-msg-1",
        message_hash="hash-1",
        subject=subject,
        sender=sender,
        sender_domain=sender_domain,
        date="Fri, 27 Nov 2026 10:00:00 +0530",
        body=body,
        headers=headers or {},
    )


def test_auth_results_normal_pass() -> None:
    em = _sample_email(
        headers={"Authentication-Results": "spf=pass smtp.mailfrom=tcs.com; dkim=pass"}
    )
    ev = check_auth_results(em)
    assert ev.status == "pass"
    assert ev.simulated is False


def test_auth_results_fail() -> None:
    em = _sample_email(headers={"Authentication-Results": "spf=fail (IP mismatch); dkim=fail"})
    ev = check_auth_results(em)
    assert ev.status == "fail"
    assert "Authentication failure" in ev.summary


def test_auth_results_malformed_and_missing() -> None:
    em = _sample_email(headers={})
    ev = check_auth_results(em)
    assert ev.status == "unknown"


def test_auth_results_simulated_only_when_enabled() -> None:
    headers = {
        "Authentication-Results": "spf=none",
        "X-FreshStart-Sim-Auth": "spf=pass; dkim=pass",
    }
    em = _sample_email(headers=headers)

    # When sandbox_sim_auth is False -> uses standard header (none -> suspicious)
    ev_live = check_auth_results(em, sandbox_sim_auth=False)
    assert ev_live.simulated is False
    assert ev_live.status == "suspicious"

    # When sandbox_sim_auth is True -> honours simulation header and marks simulated
    ev_sim = check_auth_results(em, sandbox_sim_auth=True)
    assert ev_sim.simulated is True
    assert ev_sim.status == "pass"


@pytest.mark.asyncio
async def test_domain_age_established() -> None:
    em = _sample_email(sender="hr@tcs.com")
    ev = await check_domain_age(em)
    assert ev.status == "pass"
    assert ev.detail.get("age_days") is not None
    assert ev.detail["age_days"] >= 30


@pytest.mark.asyncio
async def test_domain_age_young_lookalike() -> None:
    em = _sample_email(sender="hr@infosys-careers-portal.in")
    ev = await check_domain_age(em)
    assert ev.status == "suspicious"
    assert ev.detail.get("age_days") is not None
    assert ev.detail["age_days"] < 30


@pytest.mark.asyncio
async def test_domain_age_timeout_or_error_fail_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    async def mock_rdap(_domain: str, timeout: float = 3.0):
        raise TimeoutError("RDAP gateway timed out")

    monkeypatch.setattr(rdap, "get_domain_age_days", mock_rdap)
    em = _sample_email(sender="hr@unknown-fast-domain.biz")
    ev = await check_domain_age(em)
    assert ev.status == "unknown"


def test_lookalike_exact_match() -> None:
    em = _sample_email(sender="hr@tcs.com")
    ev = check_lookalike(em, official_domain="tcs.com")
    assert ev.status == "pass"
    assert "matches" in ev.summary.lower()


def test_lookalike_detected() -> None:
    em = _sample_email(sender="hr@infosys-careers-portal.in")
    ev = check_lookalike(em, official_domain="infosys.com")
    assert ev.status == "fail"
    assert "lookalike" in ev.summary.lower()


def test_lookalike_unknown_official_domain() -> None:
    em = _sample_email(sender="hr@random-startup.io")
    ev = check_lookalike(em, official_domain=None)
    assert ev.status == "unknown"


def test_money_request_detected() -> None:
    body = "Please pay registration fee of Rs 4,500 via UPI to hr@ybl to reserve seat."
    em = _sample_email(body=body)
    ev = check_money_request(em)
    assert ev.status == "fail"
    assert len(ev.detail["fee_matches"]) > 0 or len(ev.detail["upi_matches"]) > 0


def test_money_request_clean() -> None:
    body = "Your CTC will be INR 7,00,000. Report to Bangalore campus on Jan 15."
    em = _sample_email(body=body)
    ev = check_money_request(em)
    assert ev.status == "pass"


def test_money_request_disclaimer_not_flagged() -> None:
    body = (
        "Congratulations! We offer you the position of Systems Engineer.\n"
        "TCS never asks for any registration fee, security deposit, or payment at any stage.\n"
    )
    em = _sample_email(body=body)
    ev = check_money_request(em)
    assert ev.status == "pass"
    assert len(ev.detail["fee_matches"]) == 0


@pytest.mark.asyncio
async def test_official_source_known_match() -> None:
    ev = await check_official_source("Tata Consultancy Services", "email-1")
    assert ev.status == "pass"
    assert ev.detail.get("official_domain") == "tcs.com"
    assert ev.detail.get("fraud_advisory") is not None


@pytest.mark.asyncio
async def test_official_source_unknown_never_matches() -> None:
    ev = await check_official_source("Random Nonexistent Ventures Inc", "email-2")
    assert ev.status == "unknown"
    assert ev.detail.get("official_domain") is None


@pytest.mark.asyncio
async def test_non_english_body_handled() -> None:
    hindi_body = "नमस्ते। यह इंफोसिस की तरफ से प्रस्ताव पत्र है। कृपया अपनी स्वीकृति भेजें।"
    em = _sample_email(body=hindi_body)
    ev = check_money_request(em)
    assert ev.status == "pass"


@pytest.mark.asyncio
async def test_5mb_body_truncated_not_crashed() -> None:
    huge_body = "Offer details: " + ("A" * (6 * 1024 * 1024))
    em = _sample_email(body=huge_body[: 5 * 1024 * 1024])
    ev = check_money_request(em)
    assert ev.status == "pass"


@pytest.mark.asyncio
async def test_run_all_checks_parallel() -> None:
    em = _sample_email(
        sender="careers@tcs.com",
        headers={"Authentication-Results": "spf=pass; dkim=pass"},
        body="Congratulations! TCS Campus offer. No fees required.",
    )
    evs = await run_all_checks(em, employer="Tata Consultancy Services")
    assert len(evs) == 5
    names = {e.check_name for e in evs}
    assert names == {"official_source", "domain_age", "auth_results", "lookalike", "money_request"}


def test_rdap_age_uses_registration_not_transfer() -> None:
    """Edge case: an old domain transferred recently must not look young."""
    from app.services.rdap import _parse_registration_date

    events = [
        {"eventAction": "transfer", "eventDate": "2024-05-01T00:00:00Z"},
        {"eventAction": "registration", "eventDate": "1995-03-27T05:00:00Z"},
    ]
    reg = _parse_registration_date(events)
    assert reg is not None and reg.year == 1995
    assert (
        _parse_registration_date([{"eventAction": "transfer", "eventDate": "2024-05-01"}]) is None
    )


def _keenable_with(monkeypatch: pytest.MonkeyPatch, urls: list[str], calls: list[dict]) -> None:
    import json as _json

    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(
            {
                "url": str(request.url),
                "key": request.headers.get("X-API-Key"),
                "body": _json.loads(request.content),
            }
        )
        return httpx.Response(200, json={"results": [{"title": "t", "url": u} for u in urls]})

    real = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )
    monkeypatch.setenv("KEENABLE_API_KEY", "keen_test")
    monkeypatch.setenv("MODE", "live")
    from app.config import get_settings

    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_keenable_search_needs_agreeing_results(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.keenable import lookup_employer

    calls: list[dict] = []
    _keenable_with(
        monkeypatch,
        [
            "https://www.freshworks.com/company/careers/",
            "https://careers.freshworks.com/jobs",
            "https://in.linkedin.com/company/freshworks",
        ],
        calls,
    )
    res = await lookup_employer("Freshworks Inc")
    assert res["status"] == "match" and res["official_domain"] == "freshworks.com"
    assert calls[0]["url"] == "https://api.keenable.ai/v1/search"
    assert calls[0]["key"] == "keen_test" and calls[0]["body"]["max_results"] == 5


@pytest.mark.asyncio
async def test_keenable_single_scam_result_is_not_official(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Edge case: one top-ranked lookalike page must not become the 'official' domain."""
    from app.services.keenable import lookup_employer

    _keenable_with(
        monkeypatch,
        ["https://freshworks-hiring.co.in/apply", "https://news.example.com/x"],
        [],
    )
    assert (await lookup_employer("Freshworks"))["status"] == "unknown"


@pytest.mark.asyncio
async def test_keenable_skipped_in_replay_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings
    from app.services.keenable import lookup_employer

    calls: list[dict] = []
    _keenable_with(monkeypatch, ["https://freshworks.com/a", "https://freshworks.com/b"], calls)
    monkeypatch.setenv("MODE", "replay")
    get_settings.cache_clear()
    assert (await lookup_employer("Freshworks"))["status"] == "unknown"
    assert calls == []
    get_settings.cache_clear()
