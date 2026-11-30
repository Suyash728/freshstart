"""Tests for FastAPI endpoints: /runs, /kill, /kill/rearm, /audit, /emails/{id}/evidence."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.db import get_conn, write_audit
from app.services import killswitch


def test_start_run_and_get_run(client: TestClient) -> None:
    # POST /runs
    resp = client.post("/runs", json={"mailbox": "fixture", "privacy_mode": False})
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    run_id = body["data"]["run_id"]
    assert body["data"]["status"] == "running"

    # GET /runs/{run_id}
    get_resp = client.get(f"/runs/{run_id}")
    assert get_resp.status_code == 200
    run_data = get_resp.json()
    assert run_data["success"] is True
    assert run_data["data"]["run"]["id"] == run_id


def test_kill_and_rearm_lifecycle(client: TestClient) -> None:
    # POST /kill
    kill_resp = client.post("/kill")
    assert kill_resp.status_code == 200
    kill_data = kill_resp.json()
    assert kill_data["success"] is True
    token = kill_data["data"]["token"]
    assert kill_data["data"]["locked"] is True

    # New run should be rejected with 423
    locked_run_resp = client.post("/runs", json={"mailbox": "fixture"})
    assert locked_run_resp.status_code == 423
    assert "lock active" in locked_run_resp.json()["error"]

    # Rearm with wrong token
    bad_rearm_resp = client.post("/kill/rearm", json={"token": "wrong-token"})
    assert bad_rearm_resp.status_code == 422

    # Rearm with correct token
    good_rearm_resp = client.post("/kill/rearm", json={"token": token})
    assert good_rearm_resp.status_code == 200
    assert good_rearm_resp.json()["data"]["locked"] is False

    # Now run succeeds again
    ok_run_resp = client.post("/runs", json={"mailbox": "fixture"})
    assert ok_run_resp.status_code == 200


def test_audit_pagination(client: TestClient, isolated_env: Path) -> None:
    killswitch.reset_for_tests()
    with get_conn(isolated_env) as conn:
        for i in range(5):
            write_audit(
                conn,
                run_id="run-audit-pagination",
                node="test_node",
                kind="decided",
                payload={"index": i},
            )

    resp = client.get("/audit?run_id=run-audit-pagination&limit=3")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert len(data["rows"]) == 3
    assert data["next_cursor"] is not None

    # Next page
    resp2 = client.get(f"/audit?run_id=run-audit-pagination&limit=3&cursor={data['next_cursor']}")
    assert resp2.status_code == 200
    data2 = resp2.json()["data"]
    assert len(data2["rows"]) == 2
    assert data2["next_cursor"] is None


def test_rerun_shows_each_email_once_with_latest_verdict_and_evidence(
    client: TestClient, isolated_env: Path
) -> None:
    """Edge case: two runs over one email must not duplicate cards or mix evidence."""
    with get_conn(isolated_env) as conn:
        for rid in ("run-a", "run-b"):
            conn.execute(
                "INSERT INTO runs (id, mailbox, mode, status) "
                "VALUES (?, 'fixture', 'replay', 'finished')",
                (rid,),
            )
            conn.execute(
                "INSERT INTO verdicts (id, email_id, run_id, verdict, reasons_json, "
                "cited_evidence_ids_json) VALUES (?, 'em-1', ?, ?, '[]', '[]')",
                (f"v-{rid}", rid, "suspicious" if rid == "run-a" else "scam"),
            )
            conn.execute(
                "INSERT INTO evidence (id, email_id, run_id, kind, status, summary, detail_json) "
                "VALUES (?, 'em-1', ?, 'money_request', 'fail', ?, '{}')",
                (f"ev-{rid}", rid, f"from {rid}"),
            )
        # The latest run owns the email row (triage upsert updates run_id).
        conn.execute(
            "INSERT INTO emails (id, run_id, message_hash, subject, sender, sender_domain, "
            "folder, received_at, is_offer) "
            "VALUES ('em-1', 'run-b', 'h', 's', 'a@b.in', 'b.in', 'INBOX', 'd', 1)"
        )

    emails = client.get("/runs/run-b").json()["data"]["emails"]
    assert len(emails) == 1
    assert emails[0]["verdict"] == "scam"

    data = client.get("/emails/em-1/evidence").json()["data"]
    assert [e["summary"] for e in data["evidence"]] == ["from run-b"]
    assert data["verdict"]["verdict"] == "scam"


def test_run_includes_actions_and_evidence_per_email(
    client: TestClient, isolated_env: Path
) -> None:
    """The dashboard gets what FreshStart did to each email, without draft bodies."""
    from app.actions.allowlist import execute_action

    with get_conn(isolated_env) as conn:
        conn.execute(
            "INSERT INTO runs (id, mailbox, mode, status) "
            "VALUES ('run-x', 'fixture', 'replay', 'x')"
        )
        conn.execute(
            "INSERT INTO emails (id, run_id, message_hash, subject, sender, sender_domain, "
            "folder, received_at, is_offer) "
            "VALUES ('em-x', 'run-x', 'h', 's', 'a@b.in', 'b.in', 'SPAM', 'd', 1)"
        )
        conn.execute(
            "INSERT INTO evidence (id, email_id, run_id, kind, status, summary, detail_json) "
            "VALUES ('ev-x', 'em-x', 'run-x', 'lookalike', 'pass', 'ok', '{}')"
        )
    execute_action("run-x", "em-x", "rescue", "em-x", {"label": "FreshStart/Rescued"})
    execute_action("run-x", "em-x", "create_draft", "em-x", {"subject": "s", "body": "secret"})

    em = client.get("/runs/run-x").json()["data"]["emails"][0]
    assert [a["action_type"] for a in em["actions"]] == ["rescue", "create_draft"]
    assert em["actions"][0]["simulated"] is True
    assert em["actions"][0]["detail"] == {"label": "FreshStart/Rescued"}
    assert "body" not in em["actions"][1]["detail"]
    assert em["evidence"][0]["kind"] == "lookalike"


def test_offers_show_latest_run_only(client: TestClient, isolated_env: Path) -> None:
    """Edge case: reruns and employer renames must not duplicate offers or reminders."""
    with get_conn(isolated_env) as conn:
        conn.execute(
            "INSERT INTO runs (id, mailbox, mode, status, started_at) "
            "VALUES ('run-new', 'fixture', 'replay', 'finished', '2026-11-30T10:00:00.000Z')"
        )
        conn.execute(
            "INSERT INTO emails (id, run_id, message_hash, subject, sender, sender_domain, "
            "folder, received_at, is_offer) "
            "VALUES ('em-1', 'run-new', 'h', 's', 'a@wipro.com', 'wipro.com', 'INBOX', 'd', 1)"
        )
        conn.execute(
            "INSERT INTO verdicts (id, email_id, run_id, verdict, reasons_json, "
            "cited_evidence_ids_json) VALUES ('v1', 'em-1', 'run-new', 'verified', '[]', '[]')"
        )
        for oid, emp, ts in [
            ("off-wipro-limited", "Wipro Limited", "2026-11-29T09:00:00.000Z"),
            ("off-wipro", "Wipro", "2026-11-30T10:00:01.000Z"),
        ]:
            conn.execute(
                "INSERT INTO offers (id, email_id, employer, role, last_mail_at, created_at) "
                "VALUES (?, 'em-1', ?, 'Engineer', 'd', ?)",
                (oid, emp, ts),
            )
        for i, (due, created) in enumerate(
            [
                ("2026-12-07T18:00:00+05:30", "2026-11-29T09:00:00.000Z"),  # stale run
                ("2026-12-05T23:59:00+05:30", "2026-11-30T10:00:02.000Z"),
                ("2026-12-05T23:59:00+05:30", "2026-11-30T10:00:03.000Z"),  # duplicate
            ]
        ):
            conn.execute(
                "INSERT INTO timeline_events (id, offer_id, email_id, title, due_at, "
                "calendar_event_id, created_at) VALUES (?, 'off-wipro', 'em-1', 'Accept', ?, "
                "'sim-x', ?)",
                (f"cal-{i}", due, created),
            )
    offers = client.get("/offers").json()["data"]["offers"]
    assert [o["employer"] for o in offers] == ["Wipro"]
    assert [d["due_at"][:10] for d in offers[0]["deadlines"]] == ["2026-12-05"]
    assert offers[0]["deadlines"][0]["simulated"] is True
