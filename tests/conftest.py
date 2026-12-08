from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest

from app.browser_adapter import BrowserSessionHandle, BrowserStepOutcome
from app.config import Settings
from app.db import Database
from app.models import WorkflowPlan, WorkflowStep


class FakeBrowserAdapter:
    """Deterministic fake BrowserAdapter for offline tests."""

    def __init__(
        self,
        step_handler: Callable[
            [BrowserSessionHandle, WorkflowStep, WorkflowPlan],
            Awaitable[BrowserStepOutcome] | BrowserStepOutcome,
        ]
        | None = None,
    ) -> None:
        self.step_handler = step_handler
        self.opened_sessions: list[BrowserSessionHandle] = []
        self.closed_sessions: list[str] = []
        self.executed_steps: list[str] = []

    async def open_session(self, run_id: str, allowed_domains: list[str]) -> BrowserSessionHandle:
        handle = BrowserSessionHandle(
            run_id=run_id,
            session_id=f"fake-session-{run_id[:6]}",
            allowed_domains=list(allowed_domains),
            state_preserved=True,
        )
        self.opened_sessions.append(handle)
        return handle

    async def execute_step(
        self, session: BrowserSessionHandle, step: WorkflowStep, plan: WorkflowPlan
    ) -> BrowserStepOutcome:
        self.executed_steps.append(step.id)
        if self.step_handler is not None:
            res = self.step_handler(session, step, plan)
            if asyncio.iscoroutine(res):
                return await res
            return res  # type: ignore[return-value]

        domain = plan.allowed_domains[0].lstrip("*.") if plan.allowed_domains else "example.com"
        url = step.target_url or f"https://{domain}/info"
        extracted = {field: f"sample-{field}" for field in step.required_fields if field != "source_urls"}
        return BrowserStepOutcome(
            success=True,
            summary=f"Collected verified details for {step.title}",
            extracted_data=extracted,
            source_urls=[url],
            domains_visited=[domain],
            browser_session_id=session.session_id,
            agent_steps_taken=2,
        )

    async def close_session(self, session: BrowserSessionHandle) -> None:
        self.closed_sessions.append(session.session_id)


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        planner_mode="heuristic",
        database_path=str(tmp_path / "test.db"),
        openai_api_key="sk-testsecretvalue1234567890",
        max_workflow_steps=5,
        max_browser_steps_per_step=6,
        step_timeout_seconds=30,
        run_timeout_seconds=60,
        auth_mode="local_owner",
        default_local_role="owner",
        allow_localhost_targets=False,
    )


@pytest.fixture
def test_db(test_settings: Settings) -> Database:
    db = Database(test_settings.database_path, secrets=test_settings.known_secret_values())
    yield db
    db.close()
