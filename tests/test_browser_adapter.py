from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import browser_use
import pytest

from app.browser_adapter import AgentStepPayload, BrowserUse109Adapter, EvidencePair
from app.config import Settings
from app.models import StepActionCategory, VerificationRule, WorkflowPlan, WorkflowStep


@pytest.mark.asyncio
async def test_browser_use_adapter_with_mocked_library(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    created_browsers: list[dict] = []
    created_agents: list[dict] = []

    class FakeBrowser:
        def __init__(self, kind: str, **kwargs) -> None:
            self.kind = kind
            self.kwargs = kwargs
            self.name = "bu-mock-123"
            self.stopped = False
            created_browsers.append({"kind": kind, "kwargs": kwargs})

        async def start(self) -> dict[str, str]:
            return {"BU_NAME": self.name}

        async def stop(self) -> list:
            self.stopped = True
            return []

    class FakeAgent:
        def __init__(self, task: str, llm=None, **kwargs) -> None:
            self.task = task
            self.llm = llm
            self.kwargs = kwargs
            created_agents.append({"task": task, "kwargs": kwargs})

        async def run(self, max_steps: int = 100, timeout: float = 1700):
            assert max_steps == 7
            assert timeout == 45.0
            payload = AgentStepPayload(
                step_completed=True,
                summary="Found pricing $19/mo",
                evidence=[EvidencePair(key="pricing", value="$19/mo")],
                source_urls=["https://example.com/pricing"],
            )
            return SimpleNamespace(
                status="completed",
                text=payload.model_dump_json(),
                structured_output=payload,
                steps=3,
                error=None,
                messages=[SimpleNamespace(parts=[SimpleNamespace(content="Visited https://example.com/pricing")])],
                final_result=lambda: payload.model_dump_json(),
                number_of_steps=lambda: 3,
            )

    monkeypatch.setattr(browser_use, "Browser", FakeBrowser)
    monkeypatch.setattr(browser_use, "Agent", FakeAgent)
    monkeypatch.setattr(browser_use, "ChatOpenAI", MagicMock(return_value="mock-chat-model"))

    settings = Settings(
        openai_api_key="sk-mock-secret-123456",
        database_path=str(tmp_path / "db.sqlite"),
        max_browser_steps_per_step=7,
        step_timeout_seconds=45,
        browser_headless=True,
    )
    adapter = BrowserUse109Adapter(settings)
    plan = WorkflowPlan(
        workflow_name="Mock Browser Test",
        original_goal="Check example.com pricing",
        allowed_domains=["example.com"],
        steps=[
            WorkflowStep(
                id="step_1",
                title="Check pricing",
                purpose="Read pricing page",
                browser_goal="Open example.com/pricing and read price",
                target_url="https://example.com/pricing",
                action_category=StepActionCategory.EXTRACT,
                expected_result="Pricing and URL",
            )
        ],
        verification=VerificationRule(completion_criteria="Done"),
    )

    session = await adapter.open_session("run123", plan.allowed_domains)
    assert session.session_id == "bu-mock-123"
    assert created_browsers[0]["kind"] == "chromium"
    assert created_browsers[0]["kwargs"]["keep_alive"] is True
    assert created_browsers[0]["kwargs"]["allowed_domains"] == ["example.com"]
    assert created_browsers[0]["kwargs"]["block_ip_addresses"] is True

    outcome = await adapter.execute_step(session, plan.steps[0], plan)
    assert outcome.success is True
    assert outcome.extracted_data == {"pricing": "$19/mo"}
    assert outcome.source_urls == ["https://example.com/pricing"]
    assert outcome.agent_steps_taken == 3
    assert "Do NOT submit forms" in created_agents[0]["task"]

    await adapter.close_session(session)
    assert session.backend_browser.stopped is True


@pytest.mark.asyncio
async def test_browser_adapter_handles_missing_credentials(tmp_path) -> None:
    settings = Settings(database_path=str(tmp_path / "db.sqlite"))
    adapter = BrowserUse109Adapter(settings)
    with pytest.raises(RuntimeError, match="Missing model configuration"):
        await adapter.open_session("run-no-key", ["example.com"])


@pytest.mark.asyncio
async def test_browser_adapter_handles_timeout_and_cancellation(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    class FakeBrowser:
        def __init__(self, kind: str, **kwargs) -> None:
            self.name = "bu-mock-timeout"

        async def start(self) -> dict:
            return {}

        async def stop(self) -> list:
            return []

    class TimeoutAgent:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def run(self, max_steps: int = 100, timeout: float = 1700):
            raise TimeoutError("agent timed out")

    monkeypatch.setattr(browser_use, "Browser", FakeBrowser)
    monkeypatch.setattr(browser_use, "Agent", TimeoutAgent)
    monkeypatch.setattr(browser_use, "ChatOpenAI", MagicMock(return_value="mock"))

    settings = Settings(
        openai_api_key="sk-mock-secret-123456",
        database_path=str(tmp_path / "db.sqlite"),
    )
    adapter = BrowserUse109Adapter(settings)
    session = await adapter.open_session("run-t", ["example.com"])
    step = WorkflowStep(
        id="step_1",
        title="Step",
        purpose="Test",
        browser_goal="Visit example.com",
        action_category=StepActionCategory.READ_ONLY,
        expected_result="Done",
    )
    plan = WorkflowPlan(
        workflow_name="Timeout",
        original_goal="Test",
        allowed_domains=["example.com"],
        steps=[step],
        verification=VerificationRule(completion_criteria="Done"),
    )

    outcome = await adapter.execute_step(session, step, plan)
    assert outcome.success is False
    assert outcome.partial is True
    assert outcome.raw_status == "timeout"
    assert "timed out" in (outcome.error or "").lower()

    # Now test CancelledError propagation
    class CancelAgent:
        def __init__(self, *args, **kwargs) -> None:
            pass

        run = AsyncMock(side_effect=asyncio.CancelledError())

    monkeypatch.setattr(browser_use, "Agent", CancelAgent)
    with pytest.raises(asyncio.CancelledError):
        await adapter.execute_step(session, step, plan)

    await adapter.close_session(session)
