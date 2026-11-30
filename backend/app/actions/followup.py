"""Follow-up draft generator for silent offers (>= 30 days without communication)."""

from __future__ import annotations

from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.config import get_settings
from app.db import get_conn, write_audit

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


def check_and_create_followup_draft(
    run_id: str,
    offer_id: str,
    employer: str,
    role: str,
    recipient: str,
    last_mail_date_str: str,
    *,
    email_id: str | None = None,
    live: bool = False,
) -> dict[str, Any] | None:
    """If last communication was >= 30 days ago, create a polite follow-up draft."""
    try:
        last_dt = parsedate_to_datetime(last_mail_date_str)
    except Exception:
        return None

    now = datetime.now(KOLKATA_TZ)
    if last_dt.tzinfo is None:
        last_dt = last_dt.replace(tzinfo=KOLKATA_TZ)

    days_silent = (now - last_dt).days
    threshold = get_settings().followup_after_days  # default 30 days

    if days_silent < threshold:
        return None

    subject = f"Following up on {role} offer - {employer}"
    body = (
        f"Dear {employer} Recruitment Team,\n\n"
        f"I hope this email finds you well. I am writing to follow up on the {role} "
        f"offer letter received on {last_mail_date_str}.\n\n"
        f"Could you please share any updates regarding the onboarding schedule and "
        f"next steps?\n\n"
        f"Thank you for your guidance.\n\n"
        f"Sincerely,\nCandidate"
    )

    with get_conn() as conn:
        # Only one follow-up draft per offer.
        row = conn.execute(
            "SELECT last_followup_at FROM offers WHERE id = ?", (offer_id,)
        ).fetchone()
        if row and row["last_followup_at"]:
            return None
        write_audit(
            conn,
            run_id=run_id,
            node="followup",
            kind="called",
            payload={"offer_id": offer_id, "days_silent": days_silent, "action": "create_draft"},
        )

    # Drafts only, via the allowlist (own transaction). FreshStart never sends.
    from app.actions.allowlist import execute_action  # local: avoid import cycle

    res = execute_action(
        run_id=run_id,
        email_id=email_id or offer_id,
        action_type="create_draft",
        target=email_id or offer_id,
        detail={
            "subject": subject,
            "recipient": recipient,
            "body": body,
            "days_silent": days_silent,
        },
        live=live,
    ).detail.get("result", {})

    with get_conn() as conn:
        conn.execute(
            "UPDATE offers SET last_followup_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') "
            "WHERE id = ?",
            (offer_id,),
        )
        write_audit(
            conn,
            run_id=run_id,
            node="followup",
            kind="received",
            payload={"offer_id": offer_id, "status": "draft_created"},
        )

    return {"offer_id": offer_id, "days_silent": days_silent, "draft_result": res}
