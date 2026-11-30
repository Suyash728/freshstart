"""Shared pytest fixtures for FreshStart backend tests."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import init_db
from app.main import create_app
from app.services import killswitch, llm


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Configure a fresh temporary SQLite DB and lock file per test."""
    db_path = tmp_path / "freshstart_test.db"
    lock_path = tmp_path / ".freshstart.lock"
    monkeypatch.setenv("SQLITE_PATH", str(db_path))
    monkeypatch.setenv("LOCK_FILE_PATH", str(lock_path))
    monkeypatch.setenv("LLM_MOCK", "0")
    monkeypatch.setenv("MODE", "live")
    monkeypatch.setenv("PRIVACY_MODE", "0")
    monkeypatch.setenv("LLM_CACHE_TTL", "0")
    get_settings.cache_clear()
    llm.cache_clear()
    killswitch.reset_for_tests()
    init_db(db_path)
    yield db_path
    killswitch.reset_for_tests()
    llm.cache_clear()
    get_settings.cache_clear()


@pytest.fixture()
def client(isolated_env: Path) -> TestClient:
    """FastAPI TestClient backed by an isolated temporary DB."""
    _ = isolated_env
    return TestClient(create_app())


def make_fake_client_factory(handlers: dict[str, Callable[[str, list[dict]], str]]):
    """Build a mock OpenAI client factory keyed by base_url substring."""

    class _Completions:
        def __init__(self, base_url: str):
            self.base_url = base_url

        def create(self, *, model: str, messages: list[dict], **_kwargs):
            for key, fn in handlers.items():
                if key in self.base_url:
                    text = fn(model, messages)
                    return SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(content=text))]
                    )
            raise TimeoutError(f"no handler for {self.base_url}")

    class _FakeClient:
        def __init__(self, base_url: str):
            self.chat = SimpleNamespace(completions=_Completions(base_url))

    def _factory(base_url: str, _api_key: str, _timeout: float):
        return _FakeClient(base_url)

    return _factory


def canned_json(payload: dict) -> str:
    """Return compact JSON string for fake LLM responses."""
    return json.dumps(payload)


@pytest.fixture(autouse=True)
def _fresh_settings_cache():
    """Never let one test's env-driven settings leak into the next."""
    yield
    get_settings.cache_clear()
