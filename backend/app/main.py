"""FastAPI entrypoint. Every response uses the envelope {success, data, error}."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.actions import telegram
from app.agents.graph import run_mailbox
from app.config import MAX_REQUEST_BYTES, get_settings
from app.db import get_conn, init_db, write_audit
from app.mailbox.fixture import FixtureMailbox
from app.mailbox.gmail import GmailMailbox
from app.services import killswitch, trace

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def ok(data: Any = None) -> dict[str, Any]:
    """Build a success response envelope."""
    return {"success": True, "data": data, "error": None}


def fail(msg: str) -> dict[str, Any]:
    """Build an error response envelope."""
    return {"success": False, "data": None, "error": msg}


class RunRequest(BaseModel):
    mailbox: str = Field(default="fixture")
    privacy_mode: bool = Field(default=False)


class RearmRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)


_background_tasks: set[asyncio.Task[Any]] = set()


async def perform_kill(source: str) -> str:
    """Halt everything: set the stop flag + lock, cancel runs, audit. Returns re-arm token.

    Shared by POST /kill (dashboard button) and Telegram /stop.
    """
    token = killswitch.request_stop()
    for task in list(_background_tasks):
        if not task.done():
            task.cancel()
    with get_conn() as conn:
        write_audit(
            conn,
            run_id="global",
            node="killswitch",
            kind="stopped",
            payload={"reason": "emergency_kill_switch_triggered", "locked": True, "source": source},
        )
    return token


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize SQLite schema; listen for Telegram /stop when a bot is configured."""
    init_db()
    poller: asyncio.Task[None] | None = None
    if telegram.configured():
        poller = asyncio.create_task(telegram.poll_for_stop(perform_kill))
    try:
        yield
    finally:
        if poller:
            poller.cancel()


def _fixture_mailbox_dir() -> Path:
    """Locate fixtures/mailbox in the container (/app/fixtures) or a repo checkout."""
    candidates = (
        Path("fixtures/mailbox"),  # container: compose mounts ./fixtures at /app/fixtures
        Path(__file__).resolve().parents[2] / "fixtures" / "mailbox",  # uvicorn from backend/
    )
    return next((p for p in candidates if p.is_dir()), candidates[-1])


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title="FreshStart API",
        version="0.1.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_methods=["GET", "POST"],
        allow_headers=["content-type"],
    )

    @application.middleware("http")
    async def enforce_size_and_security_headers(request: Request, call_next):
        content_length = request.headers.get("content-length")

        if content_length is not None:
            try:
                if int(content_length) > MAX_REQUEST_BYTES:
                    return JSONResponse(
                        status_code=413,
                        content=fail("request body exceeds 5 MB"),
                    )
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content=fail("invalid content-length header"),
                )

        body = await request.body()

        if len(body) > MAX_REQUEST_BYTES:
            return JSONResponse(
                status_code=413,
                content=fail("request body exceeds 5 MB"),
            )

        response = await call_next(request)

        for header_name, header_val in SECURITY_HEADERS.items():
            response.headers.setdefault(header_name, header_val)

        return response

    @application.exception_handler(RequestValidationError)
    async def on_validation_error(
        _: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
        msg = (f"invalid request: {where}: {first.get('msg', 'validation error')}").strip()

        return JSONResponse(
            status_code=422,
            content=fail(msg),
        )

    @application.exception_handler(StarletteHTTPException)
    async def on_http_error(
        _: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=fail(str(exc.detail)),
        )

    @application.get("/health")
    def health() -> dict[str, Any]:
        init_db()

        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()

        return ok(
            {
                "status": "up",
                "mailbox": settings.mailbox,
                "mode": settings.mode,
            }
        )

    @application.post("/runs")
    async def start_run(body: RunRequest | None = None) -> JSONResponse:
        if killswitch.is_locked():
            return JSONResponse(
                status_code=423,
                content=fail("kill switch lock active; re-arm required"),
            )

        req = body or RunRequest()

        if req.mailbox not in ("fixture", "gmail"):
            return JSONResponse(
                status_code=422,
                content=fail("mailbox must be 'fixture' or 'gmail'"),
            )

        run_id = f"run-{uuid.uuid4().hex[:8]}"

        if req.mailbox == "gmail":
            mailbox_prov = GmailMailbox()
        else:
            mailbox_prov = FixtureMailbox(_fixture_mailbox_dir())

        task = asyncio.create_task(
            run_mailbox(
                run_id=run_id,
                mailbox=mailbox_prov,
            )
        )

        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

        return JSONResponse(
            status_code=200,
            content=ok(
                {
                    "run_id": run_id,
                    "status": "running",
                    "mailbox": req.mailbox,
                    "mode": ("privacy" if req.privacy_mode else settings.mode),
                }
            ),
        )

    @application.get("/runs/{run_id}")
    def get_run(run_id: str) -> dict[str, Any]:
        with get_conn() as conn:
            run_row = conn.execute(
                "SELECT * FROM runs WHERE id = ?",
                (run_id,),
            ).fetchone()

            if not run_row:
                raise StarletteHTTPException(
                    status_code=404,
                    detail="run not found",
                )

            email_rows = conn.execute(
                "SELECT e.*, v.verdict, v.policy_hit "
                "FROM emails e "
                "LEFT JOIN verdicts v ON e.id = v.email_id AND v.run_id = e.run_id "
                "WHERE e.run_id = ?",
                (run_id,),
            ).fetchall()

            # Per-email actions and evidence for this run, so the dashboard can show
            # what FreshStart did (quarantined, rescued, reminded, drafted) in one call.
            action_rows = conn.execute(
                "SELECT email_id, action_type, status, detail_json FROM actions "
                "WHERE run_id = ? ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
            evidence_rows = conn.execute(
                "SELECT id, email_id, kind, status, summary, simulated FROM evidence "
                "WHERE run_id = ? ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()

        actions_by_email: dict[str, list[dict[str, Any]]] = {}
        for row in action_rows:
            try:
                detail = json.loads(row["detail_json"])
            except (TypeError, ValueError):
                detail = {}
            result = detail.pop("result", {}) if isinstance(detail, dict) else {}
            detail.pop("event", None)
            detail.pop("body", None)
            actions_by_email.setdefault(row["email_id"], []).append(
                {
                    "action_type": row["action_type"],
                    "status": row["status"],
                    "simulated": bool(result.get("simulated")),
                    "detail": detail,
                }
            )
        evidence_by_email: dict[str, list[dict[str, Any]]] = {}
        for row in evidence_rows:
            item = dict(row)
            item["simulated"] = bool(item["simulated"])
            evidence_by_email.setdefault(item.pop("email_id"), []).append(item)

        emails = []
        for r in email_rows:
            em = dict(r)
            em["actions"] = actions_by_email.get(em["id"], [])
            em["evidence"] = evidence_by_email.get(em["id"], [])
            emails.append(em)

        return ok({"run": dict(run_row), "emails": emails})

    @application.get("/runs/{run_id}/events")
    async def run_events(run_id: str) -> StreamingResponse:

        async def event_generator():
            while True:
                ev = await asyncio.to_thread(
                    trace.next_event,
                    run_id,
                    2.0,
                )

                if ev is None:
                    yield ": keepalive\n\n"
                    continue

                if trace.is_done(ev):
                    yield "event: done\ndata: {}\n\n"
                    break

                yield f"data: {json.dumps(ev, default=str)}\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
        )

    @application.post("/kill")
    async def kill_all() -> dict[str, Any]:
        token = await perform_kill("api")
        return ok({"status": "stopped", "locked": True, "token": token})

    @application.post("/kill/rearm")
    def rearm_killswitch(req: RearmRequest) -> JSONResponse:
        if not req.token or not req.token.strip():
            return JSONResponse(
                status_code=422,
                content=fail("token cannot be empty"),
            )

        success = killswitch.rearm(req.token)

        if not success:
            return JSONResponse(
                status_code=422,
                content=fail("invalid re-arm token"),
            )

        return JSONResponse(
            status_code=200,
            content=ok(
                {
                    "status": "rearmed",
                    "locked": False,
                }
            ),
        )

    @application.get("/audit")
    def get_audit(
        run_id: str | None = None,
        cursor: int | None = None,
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        query = "SELECT * FROM audit WHERE 1=1"
        params: list[Any] = []

        if run_id:
            query += " AND run_id = ?"
            params.append(run_id)

        if cursor is not None:
            query += " AND id > ?"
            params.append(cursor)

        query += " ORDER BY id ASC LIMIT ?"
        params.append(limit + 1)

        with get_conn() as conn:
            rows = conn.execute(query, params).fetchall()

        items = [dict(r) for r in rows[:limit]]

        for item in items:
            try:
                item["payload"] = json.loads(item["payload_json"])
            except Exception:
                item["payload"] = item["payload_json"]

        next_cursor = items[-1]["id"] if len(rows) > limit else None

        return ok(
            {
                "rows": items,
                "next_cursor": next_cursor,
            }
        )

    @application.get("/emails/{email_id}/evidence")
    def get_email_evidence(email_id: str) -> dict[str, Any]:
        with get_conn() as conn:
            email_row = conn.execute(
                "SELECT * FROM emails WHERE id = ?",
                (email_id,),
            ).fetchone()

            if not email_row:
                raise StarletteHTTPException(
                    status_code=404,
                    detail="email not found",
                )

            ev_rows = conn.execute(
                "SELECT * FROM evidence WHERE email_id = ? AND run_id = ? ORDER BY created_at ASC",
                (email_id, email_row["run_id"]),
            ).fetchall()

            verdict_row = conn.execute(
                "SELECT * FROM verdicts WHERE email_id = ? AND run_id = ?",
                (email_id, email_row["run_id"]),
            ).fetchone()

        evs = []

        for row in ev_rows:
            data = dict(row)

            try:
                data["detail"] = json.loads(data["detail_json"])
            except Exception:
                data["detail"] = {}

            evs.append(data)

        verdict_data = None

        if verdict_row:
            verdict_data = dict(verdict_row)

            try:
                verdict_data["reasons"] = json.loads(verdict_data["reasons_json"])
                verdict_data["cited_evidence_ids"] = json.loads(
                    verdict_data["cited_evidence_ids_json"]
                )
            except Exception:
                pass

        return ok(
            {
                "email": dict(email_row),
                "verdict": verdict_data,
                "evidence": evs,
            }
        )

    @application.get("/offers")
    def get_offers() -> dict[str, Any]:
        with get_conn() as conn:
            # One offer per email (the latest write wins, so a renamed employer such as
            # "Wipro" vs "Wipro Limited" doesn't show twice), still verified in its latest run.
            offers = conn.execute(
                "SELECT o.* FROM offers o "
                "JOIN emails e ON e.id = o.email_id "
                "JOIN verdicts v ON v.email_id = e.id AND v.run_id = e.run_id "
                "WHERE v.verdict = 'verified' AND o.created_at = "
                "(SELECT MAX(o2.created_at) FROM offers o2 WHERE o2.email_id = o.email_id) "
                "ORDER BY o.created_at DESC"
            ).fetchall()
            # Only reminders created by each email's latest run; each due date once.
            deadlines = conn.execute(
                "SELECT t.email_id, t.title, t.due_at, "
                "MIN(t.calendar_event_id) AS calendar_event_id "
                "FROM timeline_events t "
                "JOIN emails e ON e.id = t.email_id "
                "JOIN runs r ON r.id = e.run_id "
                "WHERE t.created_at >= r.started_at "
                "GROUP BY t.email_id, t.due_at ORDER BY t.due_at ASC"
            ).fetchall()

        by_offer: dict[str, list[dict[str, Any]]] = {}
        for d in deadlines:
            item = dict(d)
            item["simulated"] = str(item.get("calendar_event_id") or "").startswith("sim-")
            by_offer.setdefault(item.pop("email_id"), []).append(item)

        return ok(
            {
                "offers": [
                    {**dict(r), "deadlines": by_offer.get(r["email_id"], [])} for r in offers
                ],
            }
        )

    return application


app = create_app()
