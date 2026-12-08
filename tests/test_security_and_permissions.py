from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import create_app
from app.security import is_url_allowed, parse_domain_input, redact_data, redact_text, validate_url
from tests.conftest import FakeBrowserAdapter


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "file://localhost/C:/Windows/win.ini",
        "javascript:alert(1)",
        "data:text/html,<h1>hi</h1>",
        "http://127.0.0.1:8080/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://10.0.0.1/secret",
        "http://192.168.1.50/",
        "http://172.16.0.1/",
        "http://0x7f.0.0.1/",
        "http://2130706433/",
        "http://[::1]/",
        "http://localhost:8000/",
        "https://user:pass@example.com/",
        "http://internal-service.local/",
    ],
)
def test_validate_url_blocks_unsafe_schemes_and_private_targets(bad_url: str) -> None:
    ok, err = validate_url(bad_url, allow_localhost=False)
    assert not ok
    assert err


def test_domain_allowlist_enforcement() -> None:
    domains = parse_domain_input("example.com, *.docs.org")
    assert domains == ["example.com", "*.docs.org"]

    assert is_url_allowed("https://www.example.com/pricing", domains)[0] is True
    assert is_url_allowed("https://api.docs.org/guide", domains)[0] is True
    assert is_url_allowed("https://example.com.evil.com/", domains)[0] is False
    assert is_url_allowed("https://other.org/", domains)[0] is False

    with pytest.raises(ValueError):
        parse_domain_input("*")
    with pytest.raises(ValueError):
        parse_domain_input("169.254.169.254")


def test_secret_redaction_in_text_and_dicts() -> None:
    secrets = ["my-super-secret-api-key-999"]
    raw_text = (
        "Failed with key my-super-secret-api-key-999 and sk-proj-abcdef1234567890 "
        "and Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig password=hunter2!"
    )
    redacted = redact_text(raw_text, secrets)
    assert "my-super-secret-api-key-999" not in redacted
    assert "sk-proj-abcdef1234567890" not in redacted
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
    assert "hunter2!" not in redacted

    obj = {
        "api_key": "sk-1234567890abcdef",
        "Cookie": "session=abc123",
        "nested": {"authorization": "Bearer xyz123456789", "note": "ok"},
    }
    clean = redact_data(obj, secrets)
    assert clean["api_key"] == "[REDACTED]"
    assert clean["Cookie"] == "[REDACTED]"
    assert clean["nested"]["authorization"] == "[REDACTED]"
    assert clean["nested"]["note"] == "ok"


def test_role_permissions_viewer_cannot_mutate_or_run(tmp_path) -> None:
    cfg = Settings(
        planner_mode="heuristic",
        database_path=str(tmp_path / "roles.db"),
        auth_mode="token_roles",
        app_owner_token="owner-tok",
        app_viewer_token="viewer-tok",
    )
    db = Database(cfg.database_path)
    app = create_app(settings=cfg, db=db, adapter=FakeBrowserAdapter())
    client = TestClient(app)

    # Unauthenticated fails with 401
    assert client.get("/api/runs").status_code == 401

    # Owner creates a plan
    resp = client.post(
        "/api/plans",
        headers={"Authorization": "Bearer owner-tok"},
        json={"prompt": "Summarize https://example.com", "allowed_domains": "example.com"},
    )
    assert resp.status_code == 200
    run_id = resp.json()["run"]["run_id"]

    # Viewer can read runs & audit trail
    assert client.get("/api/runs", headers={"Authorization": "Bearer viewer-tok"}).status_code == 200
    assert client.get(f"/api/runs/{run_id}", headers={"Authorization": "Bearer viewer-tok"}).status_code == 200

    # Viewer CANNOT create, edit, approve, start, or cancel runs
    viewer_headers = {"Authorization": "Bearer viewer-tok"}
    assert client.post("/api/plans", headers=viewer_headers, json={"prompt": "x"}).status_code == 403
    assert client.post(f"/api/runs/{run_id}/approve-plan", headers=viewer_headers).status_code == 403
    assert client.post(f"/api/runs/{run_id}/start", headers=viewer_headers).status_code == 403
    assert client.post(f"/api/runs/{run_id}/cancel", headers=viewer_headers).status_code == 403
    db.close()
