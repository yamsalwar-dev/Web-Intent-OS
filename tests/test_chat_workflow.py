from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import create_app
from tests.conftest import FakeBrowserAdapter


def test_chat_creates_workflow_waits_for_approval_runs_audits_and_answers_followup(
    tmp_path,
) -> None:
    cfg = Settings(
        planner_mode="heuristic",
        database_path=str(tmp_path / "chat_e2e.db"),
        auth_mode="local_owner",
        default_local_role="owner",
    )
    db = Database(cfg.database_path)
    adapter = FakeBrowserAdapter()
    app = create_app(settings=cfg, db=db, adapter=adapter)
    client = TestClient(app)

    # 1. Create a chat thread
    thread_resp = client.post("/api/chat/threads", json={"title": "New Workflow Chat"})
    assert thread_resp.status_code == 200
    thread_id = thread_resp.json()["thread"]["thread_id"]

    # 2. Ask chatbot to search a product on Amazon (does NOT execute before approval)
    msg_resp = client.post(
        f"/api/chat/threads/{thread_id}/messages",
        json={"message": "I want to search Sony WH-1000XM5 headphones on Amazon and collect prices."},
    )
    assert msg_resp.status_code == 200
    bundle = msg_resp.json()
    run = bundle["active_run"]
    assert run is not None
    assert run["status"] == "draft"
    assert "amazon.com" in run["plan"]["allowed_domains"]
    assert len(adapter.executed_steps) == 0  # Not executed until approved!
    assert bundle["messages"][-1]["metadata"]["kind"] == "workflow_proposal"

    # 3. Approve and execute the proposed workflow
    run_id = run["run_id"]
    assert client.post(f"/api/runs/{run_id}/approve-plan").status_code == 200
    assert client.post(f"/api/runs/{run_id}/start?wait=true").status_code == 200

    # 4. Fetching thread posts verified run_result into chat and exposes step audit log
    after_resp = client.get(f"/api/chat/threads/{thread_id}")
    assert after_resp.status_code == 200
    after_bundle = after_resp.json()
    assert after_bundle["active_run"]["status"] == "succeeded"
    assert after_bundle["messages"][-1]["metadata"]["kind"] == "run_result"
    event_types = [e["event_type"] for e in after_bundle["audit_events"]]
    assert "plan_created" in event_types
    assert "plan_approved" in event_types
    assert "step_started" in event_types
    assert "step_finished" in event_types
    assert "run_finished" in event_types

    # 5. Follow-up question answered from verified run results + audited
    fu_resp = client.post(
        f"/api/chat/threads/{thread_id}/messages",
        json={"message": "What findings were collected?"},
    )
    assert fu_resp.status_code == 200
    fu_bundle = fu_resp.json()
    assert fu_bundle["messages"][-1]["metadata"]["kind"] == "followup_answer"
    assert any(e["event_type"] == "chat_followup" for e in fu_bundle["audit_events"])
    db.close()


def test_chat_clarification_flow_and_viewer_permissions(tmp_path) -> None:
    cfg = Settings(
        planner_mode="heuristic",
        database_path=str(tmp_path / "chat_perms.db"),
        auth_mode="token_roles",
        app_owner_token="owner-tok",
        app_viewer_token="viewer-tok",
    )
    db = Database(cfg.database_path)
    app = create_app(settings=cfg, db=db, adapter=FakeBrowserAdapter())
    client = TestClient(app)

    owner_h = {"Authorization": "Bearer owner-tok"}
    viewer_h = {"Authorization": "Bearer viewer-tok"}

    # Viewer cannot create thread
    assert client.post("/api/chat/threads", headers=viewer_h, json={}).status_code == 403

    tid = client.post("/api/chat/threads", headers=owner_h, json={}).json()["thread"]["thread_id"]

    # Ambiguous request asks clarifying question in chat
    q_resp = client.post(
        f"/api/chat/threads/{tid}/messages",
        headers=owner_h,
        json={"message": "Compare Product A and Product B pricing"},
    )
    assert q_resp.status_code == 200
    assert q_resp.json()["messages"][-1]["metadata"]["kind"] == "clarification_needed"

    # Answering in chat resolves clarification and builds the workflow
    a_resp = client.post(
        f"/api/chat/threads/{tid}/messages",
        headers=owner_h,
        json={"message": "Use producta.com and productb.com"},
    )
    assert a_resp.status_code == 200
    assert a_resp.json()["messages"][-1]["metadata"]["kind"] == "workflow_proposal"
    assert a_resp.json()["active_run"]["plan"]["allowed_domains"] == [
        "producta.com",
        "productb.com",
    ]

    # Viewer can read thread but cannot post messages
    assert client.get(f"/api/chat/threads/{tid}", headers=viewer_h).status_code == 200
    assert (
        client.post(
            f"/api/chat/threads/{tid}/messages",
            headers=viewer_h,
            json={"message": "hi"},
        ).status_code
        == 403
    )
    db.close()


def test_chat_suggests_sites_when_ambiguous_and_accepts_multi_select(tmp_path) -> None:
    cfg = Settings(
        planner_mode="heuristic",
        database_path=str(tmp_path / "chat_suggest.db"),
        auth_mode="local_owner",
        default_local_role="owner",
    )
    db = Database(cfg.database_path)
    app = create_app(settings=cfg, db=db, adapter=FakeBrowserAdapter())
    client = TestClient(app)

    tid = client.post("/api/chat/threads", json={}).json()["thread"]["thread_id"]

    # Shopping prompt with NO site specified -> suggests multiple shopping sites
    resp1 = client.post(
        f"/api/chat/threads/{tid}/messages",
        json={"message": "Find the best wireless mouse under $50"},
    )
    assert resp1.status_code == 200
    msg_meta = resp1.json()["messages"][-1]["metadata"]
    assert msg_meta["kind"] == "clarification_needed"
    suggested_domains = [s["domain"] for s in msg_meta["suggested_sites"]]
    assert "amazon.com" in suggested_domains
    assert len(suggested_domains) >= 3

    # User selects multiple sites -> builds multi-site search workflow
    resp2 = client.post(
        f"/api/chat/threads/{tid}/messages",
        json={
            "message": "Use selected reference site(s): amazon.com, bestbuy.com",
            "allowed_domains": ["amazon.com", "bestbuy.com"],
        },
    )
    assert resp2.status_code == 200
    bundle2 = resp2.json()
    assert bundle2["messages"][-1]["metadata"]["kind"] == "workflow_proposal"
    plan = bundle2["active_run"]["plan"]
    assert plan["allowed_domains"] == ["amazon.com", "bestbuy.com"]
    assert len(plan["steps"]) == 2
    assert "amazon.com" in plan["steps"][0]["target_url"]
    assert "bestbuy.com" in plan["steps"][1]["target_url"]
    db.close()


def test_chat_handles_normal_conversation_without_creating_workflow(tmp_path) -> None:
    cfg = Settings(
        planner_mode="heuristic",
        database_path=str(tmp_path / "chat_normal.db"),
        auth_mode="local_owner",
        default_local_role="owner",
    )
    db = Database(cfg.database_path)
    app = create_app(settings=cfg, db=db, adapter=FakeBrowserAdapter())
    client = TestClient(app)

    tid = client.post("/api/chat/threads", json={}).json()["thread"]["thread_id"]

    for prompt in ("hi", "what can you do?", "explain what REST API means"):
        resp = client.post(f"/api/chat/threads/{tid}/messages", json={"message": prompt})
        assert resp.status_code == 200
        bundle = resp.json()
        assert bundle["active_run"] is None
        assert bundle["messages"][-1]["metadata"]["kind"] == "chat_reply"

    assert len(db.list_runs()) == 0
    db.close()
