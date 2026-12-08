from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.action_registry import ActionRegistry, AppAction
from app.browser_adapter import BrowserStepOutcome
from app.chat_service import ChatService, ChatTurnDecision
from app.config import Settings
from app.db import Database
from app.demo_app import DemoAppStore, resolve_billing_month
from app.main import create_app
from app.models import PlanRequest, Role, RunStatus, StepStatus
from app.orchestrator import RunOrchestrator
from app.planner import WorkflowPlanner
from app.security import AuthContext
from tests.conftest import FakeBrowserAdapter


def test_dynamic_month_resolution_uses_reference_clock() -> None:
    ref = datetime(2027, 1, 15, tzinfo=UTC)
    assert resolve_billing_month("current_month", now=ref) == "2027-01"
    assert resolve_billing_month("last_month", now=ref) == "2026-12"
    assert resolve_billing_month("2025-07", now=ref) == "2025-07"
    assert resolve_billing_month("November", now=ref) == "2026-11"
    assert resolve_billing_month("all", now=ref) == "all"


@pytest.mark.asyncio
async def test_dynamically_registered_custom_action_is_planned_executed_and_recovered(
    test_settings: Settings, test_db: Database
) -> None:
    store = DemoAppStore(test_db)
    registry = ActionRegistry(store)

    # Dynamically register two brand-new actions with zero edits to planner or orchestrator
    registry.register(
        AppAction(
            name="discover_crm_accounts",
            title="Discover CRM accounts",
            description="Fetch valid CRM account IDs from internal CRM store",
            requires_facts=frozenset(),
            produces_facts=frozenset({"crm_account_id"}),
            required_fields=("accounts", "source_urls"),
            is_consequential=False,
            allowed_roles=frozenset({Role.OWNER, Role.OPERATOR}),
            handler=lambda _p, ctx, _s: BrowserStepOutcome(
                success=True,
                summary="Found CRM account ACC-42",
                extracted_data={"accounts": ["ACC-42"]},
                source_urls=["app://crm/accounts"],
                domains_visited=["app:crm"],
            ),
            cost=1,
        )
    )
    registry.register(
        AppAction(
            name="sync_crm_account",
            title="Sync CRM account profile",
            description="Synchronize CRM account profile data",
            requires_facts=frozenset({"crm_account_id"}),
            produces_facts=frozenset({"crm_synced"}),
            required_fields=("synced_id", "source_urls"),
            is_consequential=False,
            allowed_roles=frozenset({Role.OWNER, Role.OPERATOR}),
            handler=lambda p, _ctx, _s: (
                BrowserStepOutcome(
                    success=True,
                    summary="Synced ACC-42",
                    extracted_data={"synced_id": "ACC-42"},
                    source_urls=["app://crm/accounts/ACC-42"],
                )
                if p.get("account_id") == "ACC-42"
                else BrowserStepOutcome(
                    success=False,
                    summary="Account missing",
                    error="Missing crm_account_id",
                    raw_status="error",
                )
            ),
            cost=1,
        )
    )

    planner = WorkflowPlanner(test_settings, action_registry=registry)
    orch = RunOrchestrator(test_settings, test_db, planner, FakeBrowserAdapter(), action_registry=registry)
    owner = AuthContext(actor="owner-1", role=Role.OWNER)

    # Planner dynamically discovers and chains discover_crm_accounts -> sync_crm_account
    run, _ = await orch.create_plan_run(
        PlanRequest(prompt="Synchronize CRM account profile"),
        owner,
    )
    assert run.plan is not None
    assert run.plan.planning_strategy == "shortest_action_graph"
    assert [s.action_name for s in run.plan.steps] == [
        "discover_crm_accounts",
        "sync_crm_account",
    ]

    # Dynamic recovery discovery also picks discover_crm_accounts when sync_crm_account fails
    rec_candidates = registry.find_recovery_actions("sync_crm_account", Role.OWNER)
    assert [c.name for c in rec_candidates] == ["discover_crm_accounts"]

    # Force sync_crm_account alone to fail -> orchestrator dynamically recovers via discover_crm_accounts
    failing_plan = run.plan.model_copy(update={"steps": [run.plan.steps[1]]})
    orch.update_plan(run.run_id, failing_plan, owner)
    res = await orch.start_run(run.run_id, owner, background=False)
    assert res.status == RunStatus.PARTIALLY_SUCCEEDED
    assert res.step_results[0].status == StepStatus.FAILED
    assert res.step_results[1].recovered_from_step_id == "step_2"
    assert res.step_results[1].status == StepStatus.SUCCEEDED


def test_dynamic_demo_payment_creation_and_llm_turn_router(tmp_path, monkeypatch) -> None:
    cfg = Settings(
        planner_mode="auto",
        openai_api_key="sk-dynamic-test-key-123456",
        database_path=str(tmp_path / "dyn.db"),
        auth_mode="local_owner",
        default_local_role="owner",
    )
    db = Database(cfg.database_path)
    app = create_app(settings=cfg, db=db, adapter=FakeBrowserAdapter())
    client = TestClient(app)

    # Add a dynamic payment via API
    create_resp = client.post(
        "/api/demo/payments",
        json={
            "payment_id": "PAY-7777",
            "customer": "Dynamic Corp",
            "amount_usd": 999.5,
            "status": "failed",
            "billing_month": "current_month",
            "failure_reason": "Gateway timeout during 3DS",
        },
    )
    assert create_resp.status_code == 200
    assert create_resp.json()["payment"]["payment_id"] == "PAY-7777"

    # Mock LLM turn router on ChatService to confirm dynamic LLM classification works
    chat_svc: ChatService = app.state.chat_service
    monkeypatch.setattr(
        chat_svc,
        "_route_turn_with_llm",
        AsyncMock(
            return_value=ChatTurnDecision(
                intent="normal_chat",
                reply="Dynamic LLM reply: ready to help with anything!",
            )
        ),
    )

    tid = client.post("/api/chat/threads", json={}).json()["thread"]["thread_id"]
    msg_resp = client.post(
        f"/api/chat/threads/{tid}/messages",
        json={"message": "Can you draft a quick release note for me?"},
    )
    assert msg_resp.status_code == 200
    bundle = msg_resp.json()
    assert bundle["messages"][-1]["content"] == "Dynamic LLM reply: ready to help with anything!"
    assert bundle["active_run"] is None
    db.close()


def test_fake_llm_planner_receives_dynamic_actions_and_produces_hybrid_plan(tmp_path, monkeypatch) -> None:
    cfg = Settings(
        planner_mode="llm",
        openai_api_key="sk-dynamic-test-key-123456",
        database_path=str(tmp_path / "dyn_llm.db"),
    )
    db = Database(cfg.database_path)
    registry = ActionRegistry(DemoAppStore(db))
    planner = WorkflowPlanner(cfg, action_registry=registry)

    captured_prompts: list[str] = []

    class DummyAgent:
        def __init__(self, model, output_type=None, system_prompt: str = "") -> None:
            captured_prompts.append(system_prompt)

        async def run(self, user_msg: str):
            from app.models import VerificationRule, WorkflowPlan, WorkflowStep

            return SimpleNamespace(
                output=WorkflowPlan(
                    workflow_name="Dynamic App Check",
                    original_goal="Check PAY-1002",
                    planning_strategy="shortest_action_graph",
                    steps=[
                        WorkflowStep(
                            id="step_1",
                            title="Inspect PAY-1002",
                            purpose="Check failure",
                            browser_goal="Inspect PAY-1002",
                            action_category="app_action",
                            action_name="inspect_payment_failure",
                            action_params={"payment_id": "PAY-1002"},
                            expected_result="Failure reason",
                            required_fields=["payment_id", "failure_reason", "source_urls"],
                        )
                    ],
                    verification=VerificationRule(completion_criteria="Checked"),
                )
            )

    import pydantic_ai

    monkeypatch.setattr(pydantic_ai, "Agent", DummyAgent)
    monkeypatch.setattr("app.planner._build_browser_llm", lambda _s: "mock-model")

    import asyncio

    res = asyncio.run(planner.create_plan(PlanRequest(prompt="Check why PAY-1002 failed")))
    assert res.valid, res.errors
    assert "inspect_payment_failure" in captured_prompts[0]
    assert "query_monthly_metrics" in captured_prompts[0]
    db.close()
