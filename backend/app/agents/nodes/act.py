"""Act node: routes decisions strictly through the action allowlist."""

from __future__ import annotations

import time
from typing import Any

from app.actions.allowlist import execute_action
from app.actions.calendar import create_calendar_deadline
from app.actions.followup import check_and_create_followup_draft
from app.agents.schemas import Action, GraphState
from app.db import get_conn
from app.services import killswitch, trace


async def act_node(state: GraphState) -> dict[str, Any]:
    """Execute allowlisted actions (add_label, quarantine, rescue) based on verdict."""
    run_id = state["run_id"]
    killswitch.check(run_id)

    email = state["email"]
    triage = state.get("triage")
    verdict = state.get("verdict")
    budget = state["budget"]
    start_t = time.perf_counter()

    actions: list[Action] = []
    live = email.source == "gmail"  # real Gmail/Calendar effects only for real mail

    if triage and triage.injection_flagged:
        if budget.can_execute_action():
            budget.record_action()
            act = execute_action(
                run_id=run_id,
                email_id=email.id,
                action_type="quarantine",
                target=email.id,
                live=live,
                detail={"reason": "prompt_injection_flagged"},
            )
            actions.append(act)
    elif verdict and verdict.verdict == "scam":
        if budget.can_execute_action():
            budget.record_action()
            act = execute_action(
                run_id=run_id,
                email_id=email.id,
                action_type="quarantine",
                target=email.id,
                live=live,
                detail={"reason": "verdict_scam", "reasons": verdict.reasons},
            )
            actions.append(act)
    elif verdict and verdict.verdict == "verified":
        if budget.can_execute_action():
            budget.record_action()
            act = execute_action(
                run_id=run_id,
                email_id=email.id,
                action_type="add_label",
                target=email.id,
                live=live,
                detail={"label": "FreshStart/Verified"},
            )
            actions.append(act)

        # Rescue genuine offers buried in Spam
        if email.folder.upper() == "SPAM" and budget.can_execute_action():
            budget.record_action()
            act_rescue = execute_action(
                run_id=run_id,
                email_id=email.id,
                action_type="rescue",
                target=email.id,
                live=live,
                detail={"label": "FreshStart/Rescued"},
            )
            actions.append(act_rescue)

        facts = state.get("facts")
        if facts:
            with get_conn() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO offers "
                    "(id, email_id, employer, role, stage, last_mail_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        f"off-{facts.employer.lower().replace(' ', '-')}",
                        email.id,
                        facts.employer,
                        facts.role,
                        "offer",
                        email.date,
                    ),
                )

            for dl in dict.fromkeys(facts.deadlines_raw):  # de-duplicate, keep order
                if budget.can_execute_action():
                    created = create_calendar_deadline(
                        run_id=run_id,
                        email_id=email.id,
                        employer=facts.employer,
                        deadline_text=dl,
                        received_at=email.date,
                        live=live,
                    )
                    if created:
                        budget.record_action()

            # R11: a verified offer that has gone quiet gets a polite follow-up draft.
            if budget.can_execute_action():
                followup = check_and_create_followup_draft(
                    run_id=run_id,
                    offer_id=f"off-{facts.employer.lower().replace(' ', '-')}",
                    employer=facts.employer,
                    role=facts.role,
                    recipient=email.sender,
                    last_mail_date_str=email.date,
                    email_id=email.id,
                    live=live,
                )
                if followup:
                    budget.record_action()
    elif verdict and verdict.verdict == "suspicious" and budget.can_execute_action():
        budget.record_action()
        act = execute_action(
            run_id=run_id,
            email_id=email.id,
            action_type="add_label",
            target=email.id,
            live=live,
            detail={"label": "FreshStart/Suspicious"},
        )
        actions.append(act)

    elapsed_ms = int((time.perf_counter() - start_t) * 1000)

    trace.emit(
        run_id=run_id,
        node="act",
        status="ok" if actions else "none",
        email_id=email.id,
        tool="allowlist",
        ms=elapsed_ms,
    )

    return {"actions": actions, "budget": budget}
