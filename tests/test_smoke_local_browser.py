from __future__ import annotations

import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.browser_adapter import BrowserUse109Adapter
from app.config import Settings
from app.models import StepActionCategory, VerificationRule, WorkflowPlan, WorkflowStep

RUN_SMOKE = os.environ.get("RUN_BROWSER_SMOKE", "").strip() == "1"


class _SamplePageHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = (
            b"<html><head><title>Local Pricing Smoke Page</title></head>"
            b"<body><h1>Widget Pro</h1><p>Price: $29/month</p>"
            b"<ul><li>Unlimited projects</li><li>Email support</li></ul></body></html>"
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        return


@pytest.mark.skipif(
    not RUN_SMOKE,
    reason="Opt-in local browser smoke test. Set RUN_BROWSER_SMOKE=1 and an LLM API key to run.",
)
@pytest.mark.asyncio
async def test_opt_in_local_browser_smoke(tmp_path) -> None:
    server = HTTPServer(("127.0.0.1", 0), _SamplePageHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        settings = Settings.from_env()
        if not settings.has_model_credentials():
            pytest.skip("No LLM API key configured for live smoke test.")

        smoke_settings = Settings(
            llm_provider=settings.llm_provider,
            llm_model=settings.llm_model,
            openai_api_key=settings.openai_api_key,
            openai_base_url=settings.openai_base_url,
            anthropic_api_key=settings.anthropic_api_key,
            google_api_key=settings.google_api_key,
            gemini_api_key=settings.gemini_api_key,
            browser_use_api_key=settings.browser_use_api_key,
            browser_headless=True,
            max_browser_steps_per_step=6,
            step_timeout_seconds=60,
            database_path=str(tmp_path / "smoke.db"),
            allow_localhost_targets=True,
        )
        adapter = BrowserUse109Adapter(smoke_settings)
        domain = f"localhost:{port}"
        target_url = f"http://{domain}/pricing"
        plan = WorkflowPlan(
            workflow_name="Local Smoke Test",
            original_goal="Read the price and features from the local test page",
            starting_url=target_url,
            allowed_domains=[domain],
            steps=[
                WorkflowStep(
                    id="step_1",
                    title="Inspect local pricing page",
                    purpose="Read price and features",
                    browser_goal=f"Open {target_url} and extract the price and features.",
                    target_url=target_url,
                    action_category=StepActionCategory.EXTRACT,
                    expected_result="Price ($29/month) and source URL",
                    required_fields=["pricing", "source_urls"],
                )
            ],
            verification=VerificationRule(completion_criteria="Local page price extracted"),
        )
        session = await adapter.open_session("smoke1", plan.allowed_domains)
        try:
            outcome = await adapter.execute_step(session, plan.steps[0], plan)
            assert outcome.success, outcome.error
            assert "$29" in outcome.summary or "$29" in str(outcome.extracted_data)
        finally:
            await adapter.close_session(session)
    finally:
        server.shutdown()
        server.server_close()
