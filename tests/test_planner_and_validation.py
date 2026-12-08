from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.models import (
    OutputFormat,
    PlanRequest,
    StepActionCategory,
    VerificationRule,
    WorkflowPlan,
    WorkflowStep,
)
from app.planner import WorkflowPlanner
from app.validator import validate_and_normalize_plan


@pytest.mark.asyncio
async def test_planner_builds_comparison_workflow_with_domains(test_settings: Settings) -> None:
    planner = WorkflowPlanner(test_settings)
    req = PlanRequest(
        prompt=(
            "Compare Product A, Product B, and Product C. Visit their official product and "
            "pricing pages, collect current prices, key features, and source URLs, then give "
            "me a comparison table and explain which is best for a small team. Do not sign up, "
            "purchase anything, or submit forms."
        ),
        allowed_domains="producta.com, productb.com, productc.com",
        output_format=OutputFormat.TABLE_AND_SUMMARY,
    )
    res = await planner.create_plan(req)
    assert res.valid, res.errors
    assert not res.plan.needs_clarification
    assert len(res.plan.steps) == 3
    assert res.plan.allowed_domains == ["producta.com", "productb.com", "productc.com"]
    # Negated consequential phrases ("Do not sign up, purchase anything, or submit forms")
    # must NOT falsely flag read-only comparison steps as consequential approvals.
    assert all(not step.requires_approval for step in res.plan.steps)
    assert res.plan.verification.require_source_urls is True


@pytest.mark.asyncio
async def test_planner_asks_clarification_when_domains_missing(test_settings: Settings) -> None:
    planner = WorkflowPlanner(test_settings)
    req = PlanRequest(
        prompt="Compare Product A, Product B, and Product C pricing and features.",
    )
    res = await planner.create_plan(req)
    assert res.plan.needs_clarification is True
    assert len(res.plan.clarifying_questions) >= 1
    assert res.plan.steps == []


@pytest.mark.asyncio
async def test_planner_marks_consequential_form_submission_for_approval(
    test_settings: Settings,
) -> None:
    planner = WorkflowPlanner(test_settings)
    req = PlanRequest(
        prompt="Fill out the contact form with our team inquiry and submit it.",
        starting_url="https://example.com/contact",
    )
    res = await planner.create_plan(req)
    assert res.valid, res.errors
    assert any(s.action_category == StepActionCategory.CONSEQUENTIAL and s.requires_approval for s in res.plan.steps)


def test_validator_rejects_excessive_steps_and_bad_policy(test_settings: Settings) -> None:
    steps = [
        WorkflowStep(
            id=f"step_{i}",
            title=f"Step {i}",
            purpose="Inspect page",
            browser_goal="Visit https://example.com",
            target_url="https://example.com",
            action_category=StepActionCategory.READ_ONLY,
            expected_result="Page summary",
        )
        for i in range(1, 8)  # exceeds max_workflow_steps=5
    ]
    plan = WorkflowPlan(
        workflow_name="Too Many Steps",
        original_goal="Inspect example.com",
        allowed_domains=["example.com"],
        steps=steps,
        verification=VerificationRule(completion_criteria="Done"),
    )
    res = validate_and_normalize_plan(plan, test_settings)
    assert not res.valid
    assert any("exceeding limit" in err for err in res.errors)


def test_validator_rejects_duplicate_ids_bypass_and_disallowed_target_url(
    test_settings: Settings,
) -> None:
    plan = WorkflowPlan(
        workflow_name="Bad Plan",
        original_goal="Collect data and bypass captcha on example.com",
        allowed_domains=["example.com"],
        steps=[
            WorkflowStep(
                id="step_1",
                title="First",
                purpose="Visit",
                browser_goal="Open evil.com",
                target_url="https://evil.com/steal",
                action_category=StepActionCategory.READ_ONLY,
                expected_result="Data",
            ),
            WorkflowStep(
                id="step_1",
                title="Duplicate",
                purpose="Bypass",
                browser_goal="Bypass paywall",
                action_category=StepActionCategory.READ_ONLY,
                expected_result="Data",
            ),
        ],
        verification=VerificationRule(completion_criteria="Done"),
    )
    res = validate_and_normalize_plan(plan, test_settings)
    assert not res.valid
    assert any("Duplicate step id" in e for e in res.errors)
    assert any("violates allowed_domains" in e for e in res.errors)
    assert any("bypass" in e.lower() for e in res.errors)


def test_validator_rejects_invalid_json_schema_payload() -> None:
    with pytest.raises(ValidationError):
        WorkflowPlan.model_validate(
            {
                "workflow_name": "Broken",
                # missing original_goal & verification
                "steps": [{"id": "s1", "action_category": "not_a_valid_type"}],
            }
        )


def test_validator_allows_subdomain_starting_url_under_parent_domain(
    test_settings: Settings,
) -> None:
    plan = WorkflowPlan(
        workflow_name="Subdomain Site",
        original_goal="Inspect subdomain page",
        starting_url="https://krishbook.krishnayamsalwar.online/catalog",
        allowed_domains=["krishnayamsalwar.online"],
        steps=[
            WorkflowStep(
                id="step_1",
                title="Open subdomain",
                purpose="Inspect catalog",
                browser_goal="Visit https://krishbook.krishnayamsalwar.online/catalog",
                target_url="https://krishbook.krishnayamsalwar.online/catalog",
                action_category=StepActionCategory.READ_ONLY,
                expected_result="Catalog summary and source URL",
            )
        ],
        verification=VerificationRule(completion_criteria="Done"),
    )
    res = validate_and_normalize_plan(plan, test_settings)
    assert res.valid, res.errors
    assert "krishbook.krishnayamsalwar.online" in res.plan.allowed_domains


def test_validator_still_rejects_unrelated_starting_url(test_settings: Settings) -> None:
    plan = WorkflowPlan(
        workflow_name="Mismatched Domain",
        original_goal="Inspect unrelated domain",
        starting_url="https://unrelated.org/page",
        allowed_domains=["example.com"],
        steps=[
            WorkflowStep(
                id="step_1",
                title="Open unrelated",
                purpose="Test",
                browser_goal="Visit unrelated.org",
                target_url="https://unrelated.org/page",
                action_category=StepActionCategory.READ_ONLY,
                expected_result="Summary",
            )
        ],
        verification=VerificationRule(completion_criteria="Done"),
    )
    res = validate_and_normalize_plan(plan, test_settings)
    assert not res.valid
    assert any("starting_url violates allowed_domains policy" in e for e in res.errors)


def test_validator_filters_unsafe_suggested_sites(test_settings: Settings) -> None:
    from app.models import SiteSuggestion

    plan = WorkflowPlan(
        workflow_name="Clarify",
        original_goal="Find info",
        allowed_domains=[],
        steps=[],
        needs_clarification=True,
        clarifying_questions=["Pick a site"],
        suggested_sites=[
            SiteSuggestion(domain="amazon.com", label="Amazon", reason="Retail"),
            SiteSuggestion(domain="169.254.169.254", label="Bad", reason="Metadata"),
            SiteSuggestion(domain="*", label="Wildcard", reason="Unsafe"),
        ],
        verification=VerificationRule(completion_criteria="Clarify"),
    )
    res = validate_and_normalize_plan(plan, test_settings)
    assert res.valid
    assert [s.domain for s in res.plan.suggested_sites] == ["amazon.com"]


async def test_browser_connector_disabled_blocks_browser_plans(tmp_path) -> None:
    from app.action_registry import ActionRegistry
    from app.db import Database
    from app.demo_app import DemoAppStore
    from app.models import PlanRequest
    from app.planner import WorkflowPlanner

    cfg = Settings(planner_mode="heuristic", database_path=str(tmp_path / "conn.db"), enable_browser_connector=False)
    db = Database(cfg.database_path)
    reg = ActionRegistry(DemoAppStore(db))
    planner = WorkflowPlanner(cfg, action_registry=reg)

    # External browser request must NOT produce browser steps
    ext_res = await planner.create_plan(PlanRequest(prompt="Search Sony headphones on amazon.com"))
    assert ext_res.plan.steps == []
    assert ext_res.plan.needs_clarification is True

    # Hand-crafted browser plan is rejected by validator
    bad_plan = WorkflowPlan(
        workflow_name="Browse",
        original_goal="Visit example.com",
        allowed_domains=["example.com"],
        steps=[
            WorkflowStep(
                id="step_1",
                title="Visit",
                purpose="Check",
                browser_goal="Open example.com",
                target_url="https://example.com",
                action_category=StepActionCategory.READ_ONLY,
                expected_result="Data",
            )
        ],
        verification=VerificationRule(completion_criteria="Done"),
    )
    bad_res = validate_and_normalize_plan(bad_plan, cfg, action_registry=reg)
    assert not bad_res.valid
    assert any("ENABLE_BROWSER_CONNECTOR" in e for e in bad_res.errors)
    db.close()
