from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import create_app
from tests.conftest import FakeBrowserAdapter


def test_full_api_workflow_plan_edit_approve_run_audit(tmp_path) -> None:
    cfg = Settings(
        planner_mode="heuristic",
        database_path=str(tmp_path / "e2e.db"),
        auth_mode="local_owner",
        default_local_role="owner",
    )
    db = Database(cfg.database_path)
    adapter = FakeBrowserAdapter()
    app = create_app(settings=cfg, db=db, adapter=adapter)
    client = TestClient(app)

    # Render UI
    home = client.get("/")
    assert home.status_code == 200
    assert "BrowserFlow Studio" in home.text

    # 1. Plan workflow
    plan_resp = client.post(
        "/api/plans",
        json={
            "prompt": (
                "Compare Alpha and Beta. Visit their pricing pages, collect current prices, "
                "key features, and source URLs."
            ),
            "allowed_domains": "alpha.com, beta.com",
            "output_format": "table_and_summary",
        },
    )
    assert plan_resp.status_code == 200
    run = plan_resp.json()["run"]
    run_id = run["run_id"]
    assert run["status"] == "draft"
    assert len(run["plan"]["steps"]) == 2

    # 2. Edit plan
    edited = run["plan"]
    edited["workflow_name"] = "Alpha vs Beta Edited"
    edit_resp = client.put(f"/api/runs/{run_id}/plan", json=edited)
    assert edit_resp.status_code == 200
    assert edit_resp.json()["run"]["plan"]["workflow_name"] == "Alpha vs Beta Edited"

    # 3. Approve plan explicitly
    approve_resp = client.post(f"/api/runs/{run_id}/approve-plan")
    assert approve_resp.status_code == 200

    # 4. Run synchronously via wait=true
    start_resp = client.post(f"/api/runs/{run_id}/start?wait=true")
    assert start_resp.status_code == 200
    finished = start_resp.json()["run"]
    assert finished["status"] == "succeeded"
    assert finished["verification_summary"]["overall_passed"] is True
    assert "Alpha vs Beta Edited" in finished["final_output"]

    # 5. View run with audit_view recording
    detail_resp = client.get(f"/api/runs/{run_id}?record_view=true")
    assert detail_resp.status_code == 200
    event_types = [e["event_type"] for e in detail_resp.json()["audit_events"]]
    assert event_types == [
        "plan_created",
        "plan_edited",
        "plan_approved",
        "run_started",
        "step_started",
        "step_finished",
        "step_started",
        "step_finished",
        "run_finished",
        "run_viewed",
    ]
    db.close()


def test_landing_auth_register_login_and_studio_routes(tmp_path) -> None:
    cfg = Settings(
        planner_mode="heuristic",
        database_path=str(tmp_path / "auth.db"),
        auth_mode="token_roles",
    )
    db = Database(cfg.database_path)
    app = create_app(settings=cfg, db=db, adapter=FakeBrowserAdapter())
    client = TestClient(app)

    landing = client.get("/")
    assert landing.status_code == 200
    assert "/login?next=/studio" in landing.text
    studio_unauth = client.get("/studio", follow_redirects=False)
    assert studio_unauth.status_code == 302
    assert studio_unauth.headers["location"] == "/login?next=/studio"
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200

    # Unauthenticated API call in token_roles mode is rejected
    assert client.get("/api/config").status_code == 401

    # Register creates user + sets session cookie
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Alex Rivera",
            "email": "alex@example.com",
            "password": "strong-password-123",
        },
    )
    assert reg_resp.status_code == 200
    assert reg_resp.json()["user"]["email"] == "alex@example.com"
    assert reg_resp.json()["token"].startswith("bfs_")

    # Signed-in user accesses /studio directly without redirect
    studio_auth = client.get("/studio", follow_redirects=False)
    assert studio_auth.status_code == 200
    assert "New Workflow Chat" in studio_auth.text

    # Session cookie authenticates subsequent requests as alex@example.com
    cfg_resp = client.get("/api/config")
    assert cfg_resp.status_code == 200
    assert cfg_resp.json()["actor"] == "alex@example.com"
    assert client.get("/api/auth/me").json()["user"]["full_name"] == "Alex Rivera"

    # Cookie-authenticated POST without X-CSRF-Token fails with 403; valid X-CSRF-Token succeeds
    assert client.post("/api/auth/logout").status_code == 403
    csrf_tok = client.cookies.get("bf_csrf") or ""
    assert csrf_tok
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_tok}).status_code == 200
    assert client.get("/api/config").status_code == 401

    # Wrong password rejected, correct password restores session
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "alex@example.com", "password": "wrong"},
        ).status_code
        == 401
    )
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "alex@example.com", "password": "strong-password-123"},
    )
    assert login_resp.status_code == 200
    csrf_tok = client.cookies.get("bf_csrf") or ""
    assert client.get("/api/config").json()["actor"] == "alex@example.com"

    # Human-readable run title, status filter, and 24h draft soft-archiving
    p = client.post(
        "/api/plans",
        headers={"X-CSRF-Token": csrf_tok},
        json={"prompt": "I want to investigate why PAY-1002 failed"},
    ).json()
    rid = p["run"]["run_id"]
    assert p["run"]["plan"]["workflow_name"] == "Investigate payment PAY-1002"
    assert len(client.get("/api/runs?status=draft").json()["runs"]) == 1
    assert len(client.get("/api/runs?status=succeeded").json()["runs"]) == 0

    with db._lock:
        db._conn.execute("UPDATE runs SET updated_at = '2020-01-01T00:00:00+00:00' WHERE run_id = ?", (rid,))
        db._conn.commit()
    assert len(client.get("/api/runs").json()["runs"]) == 0
    archived_runs = client.get("/api/runs?include_archived=true").json()["runs"]
    assert len(archived_runs) == 1 and archived_runs[0]["archived"] is True
    db.close()
