"""3-tier LLM router. EVERY model call in FreshStart goes through this module.

Tier 1 Groq: openai/gpt-oss-20b (triage), openai/gpt-oss-120b (extract, decide)
Tier 2 Gemini: gemini-3.5-flash-lite
Tier 3 local vLLM: nvidia/Qwen3-14B-NVFP4 (Privacy Mode / offline fallback)
3 s timeout per tier; schema fail -> retry once -> next tier.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from openai import OpenAI, OpenAIError
from pydantic import BaseModel, ValidationError

from app.config import (
    LLM_TIMEOUT_SECONDS,
    PINNED_GEMINI_MODEL,
    PINNED_GROQ_DECIDE_MODEL,
    PINNED_GROQ_TRIAGE_MODEL,
    PINNED_LOCAL_MODEL,
    get_settings,
)

TaskKind = Literal["triage", "extract", "decide", "timeline"]

_TRUE = {"1", "true", "yes", "on"}


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _TRUE


@dataclass(frozen=True)
class TierConfig:
    """Provider endpoint + model configuration for one router tier."""

    name: str
    base_url: str
    key_env: str
    model: str
    timeout: float = LLM_TIMEOUT_SECONDS


@dataclass
class LLMResult:
    """Result returned by the router with tier and latency metadata."""

    text: str
    tier_used: str
    model: str
    ms: int


class AllTiersFailed(RuntimeError):
    """Raised when every configured tier fails or returns invalid structured output."""


class LLMDisabled(AllTiersFailed):
    """Raised instead of calling a model in replay or mock mode."""


def _groq_model_for_task(task: TaskKind) -> str:
    settings = get_settings()
    if task == "triage":
        return settings.groq_triage_model or PINNED_GROQ_TRIAGE_MODEL
    return settings.groq_decide_model or PINNED_GROQ_DECIDE_MODEL


def _build_tiers(task: TaskKind) -> dict[str, TierConfig]:
    settings = get_settings()
    return {
        "groq": TierConfig(
            name="groq",
            base_url="https://api.groq.com/openai/v1",
            key_env="GROQ_API_KEY",
            model=_groq_model_for_task(task),
            timeout=LLM_TIMEOUT_SECONDS,
        ),
        "gemini": TierConfig(
            name="gemini",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            key_env="GEMINI_API_KEY",
            model=settings.gemini_model or PINNED_GEMINI_MODEL,
            timeout=LLM_TIMEOUT_SECONDS,
        ),
        "local": TierConfig(
            name="local",
            base_url=settings.local_llm_base_url,
            key_env="LOCAL_LLM_API_KEY",
            model=settings.local_llm_model or PINNED_LOCAL_MODEL,
            timeout=LLM_TIMEOUT_SECONDS,
        ),
    }


def tier_order(privacy_mode: bool = False) -> tuple[str, ...]:
    """Return ordered tier names respecting Privacy Mode."""
    if privacy_mode or get_settings().privacy_mode or _env_flag("PRIVACY_MODE"):
        return ("local",)
    return ("groq", "gemini", "local")


_CACHE_MAX = 256
_cache: OrderedDict[str, tuple[float, LLMResult]] = OrderedDict()
_cache_lock = threading.Lock()


def _cache_key(
    messages: list[dict[str, str]],
    task: TaskKind,
    order: tuple[str, ...],
    schema_name: str,
) -> str:
    blob = json.dumps([messages, task, order, schema_name], sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _cache_get(key: str) -> LLMResult | None:
    with _cache_lock:
        hit = _cache.get(key)
        if hit is None:
            return None
        expires, result = hit
        if expires < time.monotonic():
            del _cache[key]
            return None
        _cache.move_to_end(key)
        return result


def _cache_put(key: str, result: LLMResult, ttl: int) -> None:
    with _cache_lock:
        _cache[key] = (time.monotonic() + ttl, result)
        _cache.move_to_end(key)
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)


def cache_clear() -> None:
    """Clear the in-memory LLM response cache."""
    with _cache_lock:
        _cache.clear()


ClientFactory = Callable[[str, str, float], OpenAI]


def default_client_factory(base_url: str, api_key: str, timeout: float) -> OpenAI:
    """Create an OpenAI-compatible client with explicit timeout and zero hidden retries."""
    return OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0)


def _call_tier(
    tier: TierConfig,
    api_key: str,
    messages: list[dict[str, str]],
    client_factory: ClientFactory,
    **kwargs: object,
) -> LLMResult:
    call_kwargs = dict(kwargs)
    if tier.name == "local":
        call_kwargs.setdefault("extra_body", {"chat_template_kwargs": {"enable_thinking": False}})
    start = time.perf_counter()
    client = client_factory(tier.base_url, api_key, tier.timeout)
    resp = client.chat.completions.create(
        model=tier.model,
        messages=messages,  # type: ignore[arg-type]
        **call_kwargs,
    )
    text = resp.choices[0].message.content or ""
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return LLMResult(text=text, tier_used=tier.name, model=tier.model, ms=elapsed_ms)


def _resolve_api_key(tier: TierConfig) -> str:
    if tier.name == "local":
        return os.environ.get(tier.key_env) or get_settings().local_llm_api_key or "EMPTY"
    return os.environ.get(tier.key_env, "")


def chat(
    messages: list[dict[str, str]],
    *,
    task: TaskKind = "decide",
    privacy_mode: bool = False,
    tiers: tuple[str, ...] | None = None,
    client_factory: ClientFactory = default_client_factory,
    **kwargs: object,
) -> LLMResult:
    """Execute a chat completion across tiers with 3 s timeout and fallback."""
    settings = get_settings()
    if settings.llm_mock or _env_flag("LLM_MOCK") or settings.mode.lower() == "replay":
        last = str(messages[-1].get("content", "")) if messages else ""
        return LLMResult(text=f"[mock:{task}] {last[:80]}", tier_used="mock", model="mock", ms=0)

    order = tiers or tier_order(privacy_mode)
    ttl = settings.llm_cache_ttl
    key = _cache_key(messages, task, order, "text") if ttl > 0 else ""
    if key and (hit := _cache_get(key)) is not None:
        return hit

    errors: list[str] = []
    tier_map = _build_tiers(task)
    for name in order:
        tier = tier_map[name]
        api_key = _resolve_api_key(tier)
        if not api_key:
            errors.append(f"{name}: missing {tier.key_env}")
            continue
        try:
            result = _call_tier(tier, api_key, messages, client_factory, **kwargs)
        except (OpenAIError, TimeoutError, OSError, ValueError) as exc:
            errors.append(f"{name}: {type(exc).__name__}: {exc}"[:200])
            continue
        if key:
            _cache_put(key, result, ttl)
        return result

    raise AllTiersFailed("; ".join(errors))


def chat_structured[T: BaseModel](
    messages: list[dict[str, str]],
    schema: type[T],
    *,
    task: TaskKind = "decide",
    privacy_mode: bool = False,
    tiers: tuple[str, ...] | None = None,
    client_factory: ClientFactory = default_client_factory,
) -> tuple[T, LLMResult]:
    """Call the router and validate JSON output with Pydantic (1 retry per tier -> next tier)."""
    settings = get_settings()
    if settings.llm_mock or _env_flag("LLM_MOCK") or settings.mode.lower() == "replay":
        # Replay / mock: never reach a model, even when API keys are present.
        # Callers fall back to their deterministic code path.
        raise LLMDisabled("model calls disabled (MODE=replay or LLM_MOCK=1)")
    order = tiers or tier_order(privacy_mode)
    tier_map = _build_tiers(task)
    errors: list[str] = []

    for name in order:
        tier = tier_map[name]
        api_key = _resolve_api_key(tier)
        if not api_key:
            errors.append(f"{name}: missing {tier.key_env}")
            continue

        for attempt in range(2):
            try:
                res = _call_tier(
                    tier,
                    api_key,
                    messages,
                    client_factory,
                    response_format={"type": "json_object"},
                )
                parsed = schema.model_validate_json(res.text)
                return parsed, res
            except (ValidationError, json.JSONDecodeError, ValueError) as exc:
                errors.append(f"{name}[{attempt}]: schema error: {type(exc).__name__}"[:200])
                continue
            except (OpenAIError, TimeoutError, OSError) as exc:
                errors.append(f"{name}[{attempt}]: {type(exc).__name__}: {exc}"[:200])
                break

    raise AllTiersFailed("; ".join(errors))
