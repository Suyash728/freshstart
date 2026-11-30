"""Application settings and PII masking helper."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Pinned model IDs (do not alter without explicit approval).
PINNED_GROQ_TRIAGE_MODEL = "openai/gpt-oss-20b"
PINNED_GROQ_DECIDE_MODEL = "openai/gpt-oss-120b"
PINNED_GEMINI_MODEL = "gemini-3.5-flash-lite"
PINNED_LOCAL_MODEL = "nvidia/Qwen3-14B-NVFP4"
LLM_TIMEOUT_SECONDS = 3.0
MAX_REQUEST_BYTES = 5 * 1024 * 1024  # 5 MB hard cap

_AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_IFSC_RE = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
_PHONE_RE = re.compile(r"(?:\+91[\s-]?|0)?\b[6-9]\d{4}[\s-]?\d{5}\b")
_UPI_RE = re.compile(
    r"\b[a-zA-Z0-9._-]{2,}@"
    r"(?:okicici|okaxis|okhdfcbank|oksbi|ybl|ibl|axl|paytm|upi|apl|fbl|kotak|indus|sbi|"
    r"barodampay|pnb|boi|federal|icici|hdfcbank|airtel|jio|slice|pingpay|waicici|wahdfcbank|wasbi)\b"
    # A UPI ID ends at the handle; "alerts@sbi.co.in" is an email address, not UPI.
    r"(?!\.[a-zA-Z])",
    re.IGNORECASE,
)
_BANK_ACCT_RE = re.compile(r"\b\d{9,18}\b")


def mask(text: str) -> str:
    """Redact Aadhaar, PAN, phone, UPI IDs, IFSC, and bank account numbers from logs and audits."""
    if not text:
        return text
    masked = _PAN_RE.sub("[REDACTED_PAN]", text)
    masked = _IFSC_RE.sub("[REDACTED_IFSC]", masked)
    masked = _UPI_RE.sub("[REDACTED_UPI]", masked)
    masked = _AADHAAR_RE.sub("[REDACTED_AADHAAR]", masked)
    masked = _PHONE_RE.sub("[REDACTED_PHONE]", masked)
    masked = _BANK_ACCT_RE.sub("[REDACTED_BANK]", masked)
    return masked


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables."""

    model_config = SettingsConfigDict(extra="ignore")

    mailbox: str = "fixture"
    mode: str = "live"
    sandbox_sim_auth: bool = False
    privacy_mode: bool = False
    llm_mock: bool = False

    groq_api_key: str = ""
    groq_triage_model: str = PINNED_GROQ_TRIAGE_MODEL
    groq_decide_model: str = PINNED_GROQ_DECIDE_MODEL

    gemini_api_key: str = ""
    gemini_model: str = PINNED_GEMINI_MODEL

    local_llm_base_url: str = "http://localhost:8001/v1"
    local_llm_model: str = PINNED_LOCAL_MODEL
    local_llm_api_key: str = "EMPTY"

    keenable_api_key: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    max_llm_calls_per_run: int = 30
    max_actions_per_run: int = 20
    followup_after_days: int = 30
    llm_cache_ttl: int = 300

    google_client_secret_path: str = "~/.config/freshstart/client_secret.json"
    google_token_path: str = "~/.config/freshstart/token.json"

    sqlite_path: str = "./data/freshstart.db"
    lock_file_path: str = "./data/.freshstart.lock"

    # Extra origins (e.g. a LAN IP for phone testing) go in CORS_ORIGINS, never in code.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    rearm_token_secret: str = ""

    def cors_origin_list(self) -> list[str]:
        """Return explicit non-wildcard CORS origins."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip() and origin.strip() != "*"
        ]

    def sqlite_db_path(self) -> Path:
        """Return Path for SQLite DB file."""
        return Path(self.sqlite_path)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance (tests can clear cache when env changes)."""
    return Settings()
