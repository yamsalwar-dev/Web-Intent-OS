from __future__ import annotations

import asyncio

import pytest

from app.browser_adapter import BrowserSessionHandle, BrowserStepOutcome
from app.config import Settings
from app.db import Database
from app.models import (
    ApprovalDecisionRequest,
    OutputFormat,
    PlanRequest,
    Role,
    RunStatus,
    StepActionCategory,
    StepStatus,
    VerificationRule,
    WorkflowPlan,
    WorkflowStep,
)
from app.orchestrator import RunOrchestrator
from app.planner import WorkflowPlanner
from app.security import AuthContext
from tests.conftest import FakeBrowserAdapter


@pytest.mark.asyncio
async def test_run_approval_gate_is_scoped_per_action(test_settings: Settings, test_db: Database) -> None:
    adapter = FakeBrowserAdapter()
    planner = WorkflowPlanner(test_settings)
    orch = RunOrchestrator(test_settings, test_db, planner, adapter)
    owner = AuthContext(actor="owner-1", role=Role.OWNER)

    run, _ = await orch.create_plan_run(
        PlanRequest(prompt="Inspect https://example.com", allowed_domains="example.com"),
        owner,
    )
    # Replace plan with two distinct consequential steps to ensure approval is NOT reused
    two_step_plan = WorkflowPlan(
        workflow_name="Two Consequential Steps",
        original_goal="Submit step A then step B",
        allowed_domains=["example.com"],
        steps=[
            WorkflowStep(
                id="step_a",
                title="Submit inquiry",
                purpose="Submit form A",
                browser_goal="Submit inquiry form on example.com/a",
                target_url="https://example.com/a",
                action_category=StepActionCategory.CONSEQUENTIAL,
                expected_result="Confirmation A",
                requires_approval=True,
            ),
            WorkflowStep(
                id="step_b",
                title="Send confirmation",
                purpose="Submit form B",
                browser_goal="Send confirmation message on example.com/b",
                target_url="https://example.com/b",
                action_category=StepActionCategory.CONSEQUENTIAL,
                expected_result="Confirmation B",
                requires_approval=True,
            ),
        ],
        verification=VerificationRule(completion_criteria="Both approved actions completed"),
    )
    orch.update_plan(run.run_id, two_step_plan, owner)

    await orch.start_run(run.run_id, owner, background=True)

    # Wait for step_a approval gate
    for _ in range(40):
        cur = test_db.get_run(run.run_id)
        if cur and cur.status == RunStatus.AWAITING_APPROVAL and cur.pending_approval:
            break
        await asyncio.sleep(0.02)

    cur = test_db.get_run(run.run_id)
    assert cur is not None
    assert cur.status == RunStatus.AWAITING_APPROVAL
    assert cur.pending_approval is not None
    assert cur.pending_approval.step_id == "step_a"
    assert cur.pending_approval.target_site == "https://example.com/a"

    # Approve step_a only
    orch.decide_approval(
        run.run_id,
        cur.pending_approval.approval_id,
        ApprovalDecisionRequest(decision="approve", reason="Approved A"),
        owner,
    )

    # Must pause AGAIN for step_b!
    for _ in range(40):
        cur = test_db.get_run(run.run_id)
        if (
            cur
            and cur.status == RunStatus.AWAITING_APPROVAL
            and cur.pending_approval
            and cur.pending_approval.step_id == "step_b"
        ):
            break
        await asyncio.sleep(0.02)

    cur = test_db.get_run(run.run_id)
    assert cur is not None
    assert cur.status == RunStatus.AWAITING_APPROVAL
    assert cur.pending_approval is not None
    assert cur.pending_approval.step_id == "step_b"

    # Reject step_b -> stops safely with partially_succeeded (step_a succeeded, step_b cancelled)
    orch.decide_approval(
        run.run_id,
        cur.pending_approval.approval_id,
        ApprovalDecisionRequest(decision="reject", reason="Do not execute B"),
        owner,
    )

    for _ in range(40):
        cur = test_db.get_run(run.run_id)
        if cur and cur.status not in (RunStatus.RUNNING, RunStatus.AWAITING_APPROVAL):
            break
        await asyncio.sleep(0.02)

    cur = test_db.get_run(run.run_id)
    assert cur is not None
    assert cur.status == RunStatus.PARTIALLY_SUCCEEDED
    assert cur.step_results[0].status == StepStatus.SUCCEEDED
    assert cur.step_results[1].status == StepStatus.CANCELLED
    assert adapter.executed_steps == ["step_a"]
    assert len(adapter.closed_sessions) == 1


@pytest.mark.asyncio
async def test_verification_reports_missing_evidence_instead_of_success(
    test_settings: Settings, test_db: Database
) -> None:
    def missing_url_handler(
        session: BrowserSessionHandle, step: WorkflowStep, plan: WorkflowPlan
    ) -> BrowserStepOutcome:
        return BrowserStepOutcome(
            success=True,  # adapter completed without exception
            summary="Pricing looks like $10/mo",
            extracted_data={"pricing": "$10/mo"},  # missing key_features AND missing source_urls!
            source_urls=[],
            browser_session_id=session.session_id,
        )

    adapter = FakeBrowserAdapter(step_handler=missing_url_handler)
    orch = RunOrchestrator(test_settings, test_db, WorkflowPlanner(test_settings), adapter)
    owner = AuthContext(actor="owner-1", role=Role.OWNER)

    run, _ = await orch.create_plan_run(
        PlanRequest(
            prompt="Compare Acme and Beta pricing pages.",
            allowed_domains="acme.com, beta.com",
            output_format=OutputFormat.TABLE_AND_SUMMARY,
        ),
        owner,
    )
    final_run = await orch.start_run(run.run_id, owner, background=False)
    assert final_run.status == RunStatus.PARTIALLY_SUCCEEDED
    assert final_run.verification_summary is not None
    assert final_run.verification_summary["overall_passed"] is False
    assert all(not sr.verification_passed for sr in final_run.step_results)
    assert "Unavailable" in (final_run.final_output or "")


@pytest.mark.asyncio
async def test_run_cancellation_and_audit_secret_redaction(test_settings: Settings, test_db: Database) -> None:
    started_event = asyncio.Event()

    async def slow_handler(session: BrowserSessionHandle, step: WorkflowStep, plan: WorkflowPlan) -> BrowserStepOutcome:
        started_event.set()
        await asyncio.sleep(5.0)
        return BrowserStepOutcome(success=True, summary="Never reached")

    adapter = FakeBrowserAdapter(step_handler=slow_handler)
    orch = RunOrchestrator(test_settings, test_db, WorkflowPlanner(test_settings), adapter)
    owner = AuthContext(actor="owner-1", role=Role.OWNER)

    run, _ = await orch.create_plan_run(
        PlanRequest(
            prompt="Inspect https://example.com with sk-testsecretvalue1234567890",
            allowed_domains="example.com",
        ),
        owner,
    )
    await orch.start_run(run.run_id, owner, background=True)
    await asyncio.wait_for(started_event.wait(), timeout=2.0)

    cancelled_run = await orch.cancel_run(run.run_id, owner)
    assert cancelled_run.status == RunStatus.CANCELLED
    assert len(adapter.closed_sessions) == 1

    events = test_db.get_audit_events(run.run_id)
    event_types = [e.event_type for e in events]
    assert "plan_created" in event_types
    assert "run_started" in event_types
    assert "run_cancelled" in event_types
    # Secret must never appear in stored run or audit logs
    assert "sk-testsecretvalue1234567890" not in cancelled_run.prompt
    for ev in events:
        assert "sk-testsecretvalue1234567890" not in ev.message
        assert "sk-testsecretvalue1234567890" not in str(ev.details)
