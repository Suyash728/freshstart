"""Action allowlist: the ONLY path to side effects.

Hard rules:
1. Allowed actions: add_label, quarantine, create_draft, create_calendar_event, notify_self, rescue.
2. Anything else raises ActionNotAllowed and logs an audit row with kind='blocked'.
3. Never send email, delete mail, fetch untrusted links, or fill forms.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from app.agents.schemas import Action
from app.db import get_conn, write_audit
from app.services import killswitch

ALLOWED_ACTIONS: set[str] = {
    "add_label",
    "quarantine",
    "create_draft",
    "create_calendar_event",
    "notify_self",
    "rescue",
}

FORBIDDEN_ACTIONS: set[str] = {
    "send_email",
    "delete_email",
    "fetch_url",
    "fill_form",
    "send",
    "delete",
}


class ActionNotAllowed(RuntimeError):
    """Raised when an unallowed or forbidden side effect is attempted."""


def _perform(action_type: str, target: str, detail: dict[str, Any]) -> dict[str, Any]:
    """Run the real side effect for an allowlisted action (Gmail / Calendar)."""
    from app.actions import calendar, gmail_actions, telegram  # local: avoid import cycles

    if action_type == "add_label":
        return gmail_actions.apply_label(target, str(detail.get("label", "")))
    if action_type == "quarantine":
        return gmail_actions.quarantine_email(target)
    if action_type == "rescue":
        return gmail_actions.rescue_email(target)
    if action_type == "create_draft":
        return gmail_actions.create_draft(
            subject=str(detail.get("subject", "")),
            recipient=str(detail.get("recipient", "")),
            body_text=str(detail.get("body", "")),
        )
    if action_type == "create_calendar_event":
        return calendar.insert_google_event(detail.get("event", {}))
    if action_type == "notify_self":
        return telegram.send_message(str(detail.get("text", "")))
    return {"action": action_type, "noop": True}


def execute_action(
    run_id: str,
    email_id: str,
    action_type: str,
    target: str,
    detail: dict[str, Any] | None = None,
    *,
    live: bool = False,
) -> Action:
    """Execute an allowlisted side effect with audit logging.

    Raises:
        ActionNotAllowed: if action_type is not in ALLOWED_ACTIONS.
    """
    detail_payload = detail or {}

    if action_type not in ALLOWED_ACTIONS or action_type in FORBIDDEN_ACTIONS:
        # Record blocked audit entry immediately
        with get_conn() as conn:
            write_audit(
                conn,
                run_id=run_id,
                node="allowlist",
                kind="blocked",
                payload={
                    "email_id": email_id,
                    "action_type": action_type,
                    "target": target,
                    "detail": detail_payload,
                    "reason": "Action type not in allowlist or explicitly forbidden",
                },
            )
        raise ActionNotAllowed(
            f"Action '{action_type}' is forbidden. FreshStart strictly blocks sending, "
            f"deleting, opening links, and filling forms."
        )

    # The kill switch is checked again right before any side effect happens.
    killswitch.check(run_id)

    action_id = f"act-{uuid.uuid4().hex[:8]}"

    # 1) Audit the intent before touching anything external.
    with get_conn() as conn:
        write_audit(
            conn,
            run_id=run_id,
            node="allowlist",
            kind="called",
            payload={
                "action_id": action_id,
                "email_id": email_id,
                "action_type": action_type,
                "target": target,
                "detail": detail_payload,
                "live": live,
            },
        )

    # 2) Perform it: real Gmail/Calendar call for live mail, simulated for fixtures.
    result = _perform(action_type, target, detail_payload) if live else {"simulated": True}
    status = "failed" if "error" in result else "applied"
    detail_payload = {**detail_payload, "result": result}

    # 3) Record the outcome.
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO actions (id, email_id, run_id, action_type, target, status, detail_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                action_id,
                email_id,
                run_id,
                action_type,
                target,
                status,
                json.dumps(detail_payload, default=str),
            ),
        )
        write_audit(
            conn,
            run_id=run_id,
            node="allowlist",
            kind="received",
            payload={
                "action_id": action_id,
                "email_id": email_id,
                "action_type": action_type,
                "status": status,
                "simulated": bool(result.get("simulated")),
            },
        )

    return Action(
        id=action_id,
        email_id=email_id,
        action_type=action_type,  # type: ignore[arg-type]
        target=target,
        status=status,
        detail=detail_payload,
    )
