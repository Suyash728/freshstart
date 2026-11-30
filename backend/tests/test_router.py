"""Tests for the 3-tier LLM router, fallback, schema retries, and pinned models."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from app.config import (
    PINNED_GEMINI_MODEL,
    PINNED_GROQ_DECIDE_MODEL,
    PINNED_GROQ_TRIAGE_MODEL,
    PINNED_LOCAL_MODEL,
    get_settings,
)
from app.services import llm
from tests.conftest import canned_json, make_fake_client_factory


class _SampleOut(BaseModel):
    verdict: str


def test_pinned_model_ids_match_playbook() -> None:
    settings = get_settings()
    assert settings.groq_triage_model == PINNED_GROQ_TRIAGE_MODEL == "openai/gpt-oss-20b"
    assert settings.groq_decide_model == PINNED_GROQ_DECIDE_MODEL == "openai/gpt-oss-120b"
    assert settings.gemini_model == PINNED_GEMINI_MODEL == "gemini-3.5-flash-lite"
    assert settings.local_llm_model == PINNED_LOCAL_MODEL == "nvidia/Qwen3-14B-NVFP4"


def test_router_fallback_groq_timeout_to_gemini(
    isolated_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = isolated_env
    monkeypatch.setenv("GROQ_API_KEY", "g-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")

    seen_models: list[str] = []

    def groq_timeout(model: str, _msgs: list[dict]) -> str:
        seen_models.append(model)
        raise TimeoutError("3s timeout")

    def gemini_ok(model: str, _msgs: list[dict]) -> str:
        seen_models.append(model)
        return "ok-from-gemini"

    factory = make_fake_client_factory({"groq.com": groq_timeout, "googleapis.com": gemini_ok})
    res = llm.chat([{"role": "user", "content": "classify"}], task="triage", client_factory=factory)

    assert res.tier_used == "gemini"
    assert res.model == "gemini-3.5-flash-lite"
    assert res.text == "ok-from-gemini"
    assert seen_models == ["openai/gpt-oss-20b", "gemini-3.5-flash-lite"]


def test_router_structured_retries_once_then_falls_back(
    isolated_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = isolated_env
    monkeypatch.setenv("GROQ_API_KEY", "g-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")

    groq_calls = 0

    def groq_bad_json(_model: str, _msgs: list[dict]) -> str:
        nonlocal groq_calls
        groq_calls += 1
        return "{not-valid-json"

    def gemini_good(_model: str, _msgs: list[dict]) -> str:
        return canned_json({"verdict": "suspicious"})

    factory = make_fake_client_factory({"groq.com": groq_bad_json, "googleapis.com": gemini_good})
    parsed, res = llm.chat_structured(
        [{"role": "user", "content": "decide"}],
        _SampleOut,
        task="decide",
        client_factory=factory,
    )

    assert groq_calls == 2  # initial attempt + 1 retry before falling back
    assert parsed.verdict == "suspicious"
    assert res.tier_used == "gemini"


def test_router_privacy_mode_uses_only_local(isolated_env) -> None:
    _ = isolated_env
    factory = make_fake_client_factory(
        {
            "groq.com": lambda *_: (_ for _ in ()).throw(AssertionError("cloud called")),
            "localhost:8001": lambda _m, _msgs: "local-ok",
        }
    )
    res = llm.chat(
        [{"role": "user", "content": "hi"}],
        task="decide",
        privacy_mode=True,
        client_factory=factory,
    )
    assert res.tier_used == "local"
    assert res.model == "nvidia/Qwen3-14B-NVFP4"
    assert res.text == "local-ok"


def test_router_all_tiers_down_raises(isolated_env, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = isolated_env
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    factory = make_fake_client_factory({})

    with pytest.raises(llm.AllTiersFailed):
        llm.chat([{"role": "user", "content": "hi"}], client_factory=factory)


def test_structured_calls_never_reach_a_model_in_replay(
    isolated_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Edge case: replay must stay offline and free even when real keys are configured."""
    from pydantic import BaseModel

    class Out(BaseModel):
        ok: bool

    monkeypatch.setenv("MODE", "replay")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_real_looking_key")
    get_settings.cache_clear()

    def no_network(*_a, **_k):
        raise AssertionError("replay mode called a model")

    with pytest.raises(llm.LLMDisabled):
        llm.chat_structured([{"role": "user", "content": "x"}], Out, client_factory=no_network)
