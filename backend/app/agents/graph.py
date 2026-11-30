"""LangGraph 1.2.x workflow for FreshStart offer-inbox verification."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.actions import telegram
from app.actions.allowlist import execute_action
from app.agents.nodes.act import act_node
from app.agents.nodes.decide import decide_node
from app.agents.nodes.extract import extract_node
from app.agents.nodes.ingest import ingest_node
from app.agents.nodes.triage import triage_node
from app.agents.nodes.verify import verify_node
from app.agents.schemas import Budget, Email, GraphState
from app.config import get_settings
from app.db import get_conn
from app.mailbox.base import MailboxProvider
from app.mailbox.fixture import FixtureMailbox
from app.services import killswitch, trace


async def log_node(state: GraphState) -> dict[str, Any]:
    """Log node: records completion of processing for one email."""
    run_id = state["run_id"]
    killswitch.check(run_id)

    email = state["email"]
    trace.emit(
        run_id=run_id,
        node="log",
        status="done",
        email_id=email.id,
    )

    return {}


def route_after_triage(state: GraphState) -> str:
    """Conditional router following the triage node."""
    triage = state.get("triage")
    if not triage:
        return "log"
    if triage.injection_flagged:
        return "act"
    if not triage.is_offer:
        return "log"
    return "extract"


def build_graph():
    """Construct and compile the LangGraph 1.2.x state graph."""
    builder = StateGraph(GraphState)

    builder.add_node("ingest", ingest_node)
    builder.add_node("triage", triage_node)
    builder.add_node("extract", extract_node)
    builder.add_node("verify", verify_node)
    builder.add_node("decide", decide_node)
    builder.add_node("act", act_node)
    builder.add_node("log", log_node)

    builder.add_edge(START, "ingest")
    builder.add_edge("ingest", "triage")
    builder.add_conditional_edges(
        "triage",
        route_after_triage,
        {
            "extract": "extract",
            "act": "act",
            "log": "log",
        },
    )
    builder.add_edge("extract", "verify")
    builder.add_edge("verify", "decide")
    builder.add_edge("decide", "act")
    builder.add_edge("act", "log")
    builder.add_edge("log", END)

    return builder.compile()


_graph_instance = None


def get_graph():
    """Return the cached compiled LangGraph instance."""
    global _graph_instance
    if _graph_instance is None:
        _graph_instance = build_graph()
    return _graph_instance


async def process_email(run_id: str, email: Email, budget: Budget | None = None) -> GraphState:
    """Execute the full graph on a single email."""
    graph = get_graph()
    init_state: GraphState = {
        "run_id": run_id,
        "email": email,
        "evidence": [],
        "actions": [],
        "budget": budget or Budget(),
        "stop_requested": False,
    }
    result = await graph.ainvoke(init_state)
    return result


def _send_digest(run_id: str, results: list[GraphState]) -> None:
    """Tell the owner what happened, via the allowlisted notify_self action."""
    counts = {"total": len(results), "quarantined": 0, "rescued": 0, "verified": 0, "review": 0}
    for st in results:
        types = {a.action_type for a in st.get("actions", [])}
        verdict = st.get("verdict")
        if "quarantine" in types:
            counts["quarantined"] += 1
        elif "rescue" in types:
            counts["rescued"] += 1
        elif verdict and verdict.verdict == "verified":
            counts["verified"] += 1
        elif verdict and verdict.verdict == "suspicious":
            counts["review"] += 1
    # Only reminders created by this run (run ids can be reused by scripts).
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT a.detail_json FROM actions a JOIN runs r ON r.id = a.run_id "
            "WHERE a.run_id = ? AND a.action_type = 'create_calendar_event' "
            "AND a.created_at >= r.started_at",
            (run_id,),
        ).fetchall()
    due: dict[tuple[str, str], datetime] = {}
    for r in rows:
        d = json.loads(r["detail_json"])
        try:
            when = datetime.fromisoformat(str(d.get("due_at")))
        except ValueError:
            continue
        employer = str(d.get("title", "")).removeprefix("FreshStart: ")
        employer = employer.removesuffix(" Offer Acceptance Deadline")
        due[(employer, when.isoformat())] = when
    deadlines = [
        f"{emp}: {when.strftime('%-d %b, %-I:%M %p')} IST"
        for (emp, _), when in sorted(due.items(), key=lambda kv: kv[1])
    ]
    execute_action(
        run_id=run_id,
        email_id="run-digest",
        action_type="notify_self",
        target="owner",
        detail={"text": telegram.run_digest(run_id, counts, deadlines)},
        live=telegram.configured(),
    )


async def run_mailbox(
    run_id: str,
    mailbox: MailboxProvider | None = None,
    mailbox_dir: str = "./fixtures/mailbox",
) -> list[GraphState]:
    """Process emails in a mailbox sequentially, one graph invocation per email."""
    trace.open_run(run_id)
    provider = mailbox or FixtureMailbox(mailbox_dir)
    emails = provider.list_messages()

    budget = Budget()
    results: list[GraphState] = []

    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO runs (id, mailbox, mode, status) VALUES (?, ?, ?, ?)",
                (run_id, getattr(provider, "name", "fixture"), get_settings().mode, "running"),
            )

        for em in emails:
            if killswitch.is_stopped(run_id):
                trace.emit(run_id=run_id, node="killswitch", status="stopped", email_id=em.id)
                break
            res = await process_email(run_id, em, budget=budget)
            results.append(res)

        with get_conn() as conn:
            conn.execute(
                "UPDATE runs SET status = ?, finished_at = strftime('%Y-%m-%dT%H:%M:%fZ','now'), "
                "llm_calls = ?, actions_count = ? WHERE id = ?",
                ("finished", budget.llm_calls, budget.actions, run_id),
            )
        if not killswitch.is_stopped(run_id):
            _send_digest(run_id, results)
    except Exception as exc:
        trace.emit(run_id=run_id, node="graph", status="error", error=str(exc))
        with get_conn() as conn:
            conn.execute(
                "UPDATE runs SET status = 'error', error = ? WHERE id = ?",
                (str(exc)[:200], run_id),
            )
        raise
    finally:
        trace.close(run_id)

    return results
