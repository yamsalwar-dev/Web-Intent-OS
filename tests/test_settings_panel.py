from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import create_app
from tests.conftest import FakeBrowserAdapter


def test_settings_panel_owner_only_and_masked_keys(tmp_path, monkeypatch) -> None:
    for var in (
        "LLM_PROVIDER",
        "LLM_MODEL",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
        "BROWSER_USE_API_KEY",
        "OPENAI_BASE_URL",
        "BROWSER_HEADLESS",
        "MAX_WORKFLOW_STEPS",
    ):
        monkeypatch.delenv(var, raising=False)

    env_path = tmp_path / ".env"
    cfg = Settings(
        planner_mode="heuristic",
        database_path=str(tmp_path / "settings_test.db"),
        auth_mode="token_roles",
        app_owner_token="owner-tok",
        app_operator_token="operator-tok",
        app_viewer_token="viewer-tok",
    )
    db = Database(cfg.database_path)
    app = create_app(settings=cfg, db=db, adapter=FakeBrowserAdapter(), env_file=env_path)
    client = TestClient(app)

    # Viewer and Operator cannot view or edit API keys/settings
    assert client.get("/api/settings", headers={"Authorization": "Bearer viewer-tok"}).status_code == 403
    assert client.get("/api/settings", headers={"Authorization": "Bearer operator-tok"}).status_code == 403
    assert (
        client.put(
            "/api/settings",
            headers={"Authorization": "Bearer operator-tok"},
            json={"llm_provider": "openai"},
        ).status_code
        == 403
    )

    owner_headers = {"Authorization": "Bearer owner-tok"}
    # Save a key and settings
    put_resp = client.put(
        "/api/settings",
        headers=owner_headers,
        json={
            "llm_provider": "openai",
            "llm_model": "gpt-4o",
            "openai_api_key": "sk-supersecretkey987654",
            "browser_headless": False,
            "max_workflow_steps": 6,
            "planner_mode": "heuristic",
        },
    )
    assert put_resp.status_code == 200
    body = put_resp.json()
    # Raw secret MUST NEVER appear in HTTP response
    assert "sk-supersecretkey987654" not in put_resp.text
    assert body["keys"]["OPENAI_API_KEY"]["configured"] is True
    assert body["keys"]["OPENAI_API_KEY"]["masked"] == "sk-••••7654"
    assert body["resolved_provider"] == "openai"
    assert body["resolved_model"] == "gpt-4o"
    assert body["values"]["browser_headless"] is False
    assert body["values"]["max_workflow_steps"] == 6

    # Written to .env safely
    env_text = env_path.read_text(encoding="utf-8")
    assert "OPENAI_API_KEY=sk-supersecretkey987654" in env_text
    assert "MAX_WORKFLOW_STEPS=6" in env_text

    # Subsequent update without key keeps existing key intact
    keep_resp = client.put(
        "/api/settings",
        headers=owner_headers,
        json={
            "llm_provider": "openai",
            "llm_model": "gpt-4.1-mini",
            "max_workflow_steps": 7,
        },
    )
    assert keep_resp.status_code == 200
    assert keep_resp.json()["keys"]["OPENAI_API_KEY"]["configured"] is True
    assert keep_resp.json()["values"]["max_workflow_steps"] == 7

    # Readiness check succeeds without leaking key
    test_resp = client.post("/api/settings/test", headers=owner_headers)
    assert test_resp.status_code == 200
    assert "sk-supersecretkey987654" not in test_resp.text
    assert test_resp.json()["model_ready"] is True

    # Clear key explicitly
    clear_resp = client.put(
        "/api/settings",
        headers=owner_headers,
        json={
            "llm_provider": "auto",
            "clear_keys": ["OPENAI_API_KEY"],
        },
    )
    assert clear_resp.status_code == 200
    assert clear_resp.json()["keys"]["OPENAI_API_KEY"]["configured"] is False
    db.close()
