"""Tests for action allowlist enforcement and audit row recording."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.actions.allowlist import ActionNotAllowed, execute_action
from app.db import get_conn
from app.services import killswitch


def test_allowed_actions_succeed_and_audit(isolated_env: Path) -> None:
    run_id = "run-allow-1"
    email_id = "em-1"

    # Test allowed action: quarantine
    act = execute_action(
        run_id=run_id,
        email_id=email_id,
        action_type="quarantine",
        target=email_id,
        detail={"reason": "test"},
    )
    assert act.status == "applied"
    assert act.action_type == "quarantine"

    # Verify audit rows: must have called and received
    with get_conn(isolated_env) as conn:
        rows = conn.execute(
            "SELECT node, kind, payload_json FROM audit WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
        assert len(rows) == 2
        assert rows[0]["kind"] == "called"
        assert rows[1]["kind"] == "received"

        # Verify action row written
        act_row = conn.execute("SELECT * FROM actions WHERE email_id = ?", (email_id,)).fetchone()
        assert act_row is not None
        assert act_row["action_type"] == "quarantine"


@pytest.mark.parametrize(
    "forbidden_type",
    [
        "send_email",
        "delete_email",
        "fetch_url",
        "fill_form",
        "send",
        "delete",
        "arbitrary_execution",
    ],
)
def test_forbidden_actions_raise_and_record_blocked(
    isolated_env: Path, forbidden_type: str
) -> None:
    run_id = "run-forbidden-1"
    email_id = "em-forbidden-1"

    with pytest.raises(ActionNotAllowed) as exc_info:
        execute_action(
            run_id=run_id,
            email_id=email_id,
            action_type=forbidden_type,
            target=email_id,
        )

    assert "forbidden" in str(exc_info.value).lower()

    # Verify audit table recorded a 'blocked' row
    with get_conn(isolated_env) as conn:
        row = conn.execute(
            "SELECT node, kind, payload_json FROM audit WHERE run_id = ? AND kind = 'blocked'",
            (run_id,),
        ).fetchone()
        assert row is not None
        assert row["node"] == "allowlist"
        payload = json.loads(row["payload_json"])
        assert payload["action_type"] == forbidden_type


def test_live_action_dispatches_real_side_effect(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Live (Gmail-sourced) mail: the allowlist is what actually performs the side effect."""
    from app.actions import gmail_actions

    calls: list[str] = []
    monkeypatch.setattr(
        gmail_actions, "rescue_email", lambda target: calls.append(target) or {"ok": True}
    )

    act = execute_action(
        run_id="run-live", email_id="gm-1", action_type="rescue", target="gm-1", live=True
    )
    assert calls == ["gm-1"]
    assert act.detail["result"] == {"ok": True}


def test_fixture_action_never_touches_gmail(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Edge case: fixture mail is processed the same way but side effects are simulated."""
    from app.actions import gmail_actions

    def boom(*_a, **_k):
        raise AssertionError("fixture run must not call Gmail")

    monkeypatch.setattr(gmail_actions, "quarantine_email", boom)
    act = execute_action(run_id="run-fx", email_id="s1", action_type="quarantine", target="s1")
    assert act.detail["result"] == {"simulated": True}


def test_kill_switch_blocks_action_before_side_effect(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.actions import gmail_actions
    from app.services.killswitch import KillSwitchTriggered

    monkeypatch.setattr(
        gmail_actions, "apply_label", lambda *_a: pytest.fail("side effect after kill")
    )
    killswitch.request_stop()
    with pytest.raises(KillSwitchTriggered):
        execute_action(
            run_id="run-k",
            email_id="e",
            action_type="add_label",
            target="e",
            detail={"label": "x"},
            live=True,
        )
    with get_conn(isolated_env) as conn:
        assert conn.execute("SELECT COUNT(*) FROM actions").fetchone()[0] == 0
