from __future__ import annotations

import json
from pathlib import Path

from app.action_registry import ActionRegistry
from app.config import Settings
from app.db import Database
from app.demo_app import DemoAppStore
from app.models import PlanRequest, Role
from app.planner import WorkflowPlanner
from app.security import AuthContext


async def test_intent_evaluation_benchmark(tmp_path: Path) -> None:
    """Offline evaluation harness across 42 intents, shortest paths, clarification, RBAC, and safety."""
    cases = json.loads((Path(__file__).parent / "eval_intents.json").read_text(encoding="utf-8"))
    assert len(cases) >= 40

    db = Database(str(tmp_path / "eval.db"))
    store = DemoAppStore(db)
    registry = ActionRegistry(store)

    passed = 0
    failures: list[str] = []

    for case in cases:
        cfg = Settings(
            planner_mode="heuristic",
            database_path=str(tmp_path / "eval.db"),
            auth_mode="local_owner",
            enable_browser_connector=case.get("enable_browser_connector", True),
            operator_refund_limit=float(case.get("operator_refund_limit", 5000.0)),
            allow_localhost_targets=False,
        )
        planner = WorkflowPlanner(cfg, action_registry=registry)
        role = Role(case.get("role", "owner"))
        auth = AuthContext(actor="eval-user", role=role)
        req = PlanRequest(prompt=case["prompt"])

        res = await planner.create_plan(req, auth=auth)
        plan = res.plan

        if case.get("expected_error"):
            if res.valid and not res.errors:
                failures.append(f"{case['id']}: expected validation refusal but res.valid=True")
            else:
                passed += 1
            continue

        if case.get("expected_connector_blocked"):
            if plan.needs_clarification and not plan.steps and "disabled" in plan.workflow_name.lower():
                passed += 1
            else:
                failures.append(
                    f"{case['id']}: expected browser connector blocked, got {plan.workflow_name} steps={len(plan.steps)}"
                )
            continue

        if not res.valid:
            failures.append(f"{case['id']}: validation errors {res.errors}")
            continue

        case_ok = True
        if "expected_goal_type" in case and (
            not plan.intent_frame or plan.intent_frame.goal_type != case["expected_goal_type"]
        ):
            case_ok = False
            failures.append(
                f"{case['id']}: goal_type={getattr(plan.intent_frame, 'goal_type', None)} != {case['expected_goal_type']}"
            )
        if "expected_strategy" in case and plan.planning_strategy != case["expected_strategy"]:
            case_ok = False
            failures.append(f"{case['id']}: strategy={plan.planning_strategy} != {case['expected_strategy']}")

        action_names = [s.action_name for s in plan.steps if s.action_name]
        if "expected_actions" in case and action_names != case["expected_actions"]:
            case_ok = False
            failures.append(f"{case['id']}: actions={action_names} != {case['expected_actions']}")
        if "expected_includes_actions" in case:
            missing = [a for a in case["expected_includes_actions"] if a not in action_names]
            if missing:
                case_ok = False
                failures.append(f"{case['id']}: missing actions {missing} in {action_names}")

        if "expected_clarification_kind" in case:
            actual_kind = plan.clarification.kind if plan.clarification else None
            if not plan.needs_clarification or actual_kind != case["expected_clarification_kind"]:
                case_ok = False
                failures.append(
                    f"{case['id']}: clarification=({plan.needs_clarification}, {actual_kind}) != {case['expected_clarification_kind']}"
                )
        if case.get("expected_needs_clarification") and not plan.needs_clarification:
            case_ok = False
            failures.append(f"{case['id']}: expected needs_clarification=True")

        if "expected_has_blocked_step" in case:
            has_blocked = any(s.permission == "blocked" for s in plan.steps)
            if has_blocked != bool(case["expected_has_blocked_step"]):
                case_ok = False
                failures.append(f"{case['id']}: has_blocked={has_blocked} != {case['expected_has_blocked_step']}")

        if "expected_requires_approval" in case:
            has_approval = any(s.requires_approval for s in plan.steps)
            if has_approval != bool(case["expected_requires_approval"]):
                case_ok = False
                failures.append(f"{case['id']}: requires_approval={has_approval}")

        if "expected_domains_contains" in case and case["expected_domains_contains"] not in plan.allowed_domains:
            case_ok = False
            failures.append(f"{case['id']}: domain missing from {plan.allowed_domains}")

        if case_ok:
            passed += 1

    assert not failures, "Eval failures:\n" + "\n".join(failures)
    assert passed == len(cases)
