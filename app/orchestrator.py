from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from typing import TYPE_CHECKING, Any, Literal

from app.browser_adapter import BrowserAdapter, BrowserSessionHandle, BrowserStepOutcome
from app.config import Settings
from app.db import Database
from app.models import (
    ApprovalDecisionRequest,
    ApprovalRequest,
    PlanRequest,
    RunRecord,
    RunStatus,
    StepActionCategory,
    StepExecutionResult,
    StepStatus,
    WorkflowPlan,
    WorkflowStep,
    utc_now_iso,
)
from app.planner import WorkflowPlanner, _build_browser_llm
from app.security import (
    AuthContext,
    action_fingerprint,
    clamp_preview_role,
    evaluate_step_permission,
    is_url_allowed,
    parse_domain_input,
    redact_data,
    redact_text,
    require_can_approve,
    require_can_run,
    require_resource_access,
    sanitize_page_text,
    workspace_scope_for_auth,
    wrap_untrusted_content,
)
from app.validator import validate_and_normalize_plan
from app.verifier import synthesize_final_result, verify_step_outcome

if TYPE_CHECKING:
    from app.action_registry import ActionRegistry

logger = logging.getLogger(__name__)


class RunOrchestrator:
    """Coordinates planning, approval gates, step execution, verification, recovery, and audit logging."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        planner: WorkflowPlanner,
        adapter: BrowserAdapter,
        action_registry: ActionRegistry | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.planner = planner
        self.adapter = adapter
        self.action_registry = action_registry
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._cancel_flags: set[str] = set()
        self._approval_waiters: dict[str, asyncio.Event] = {}

    async def create_plan_run(self, request: PlanRequest, auth: AuthContext) -> tuple[RunRecord, list[str]]:
        require_can_run(auth)
        eval_role = clamp_preview_role(auth, request.preview_role)
        validation = await self.planner.create_plan(request, auth=auth)
        if not validation.valid and not validation.plan.needs_clarification:
            raise ValueError("; ".join(validation.errors))

        now = utc_now_iso()
        run_id = uuid.uuid4().hex[:12]
        plan = validation.plan
        if eval_role != auth.role and not any("preview" in n.lower() for n in plan.safety_notes):
            plan.safety_notes.append(f"Permissions evaluated in preview mode as role '{eval_role.value}'.")
        step_results = [
            StepExecutionResult(
                step_id=s.id,
                step_title=s.title,
                status=StepStatus.PENDING,
            )
            for s in plan.steps
        ]
        requested_domains = parse_domain_input(
            request.allowed_domains,
            allow_localhost=self.settings.allow_localhost_targets,
        )
        run = RunRecord(
            run_id=run_id,
            created_at=now,
            updated_at=now,
            created_by=auth.actor,
            status=RunStatus.DRAFT,
            prompt=request.prompt.strip(),
            starting_url=request.starting_url.strip() if request.starting_url else None,
            requested_allowed_domains=requested_domains,
            output_format=request.output_format,
            plan=plan,
            step_results=step_results,
        )
        saved = self.db.create_run(run)
        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="plan_created",
            message=(
                "Created draft plan requiring clarification."
                if plan.needs_clarification
                else f"Created draft workflow plan '{plan.workflow_name}' with {len(plan.steps)} steps."
            ),
            details={
                "workflow_name": plan.workflow_name,
                "allowed_domains": plan.allowed_domains,
                "needs_clarification": plan.needs_clarification,
                "step_ids": [s.id for s in plan.steps],
            },
        )
        return saved, validation.errors

    def update_plan(self, run_id: str, edited_plan: WorkflowPlan, auth: AuthContext) -> RunRecord:
        require_can_run(auth)
        run = self.db.get_run(run_id)
        if not run:
            raise KeyError(f"Run {run_id!r} not found.")
        require_resource_access(run.created_by, auth)
        if run.status in (RunStatus.RUNNING, RunStatus.SUCCEEDED, RunStatus.PARTIALLY_SUCCEEDED):
            raise ValueError(f"Cannot edit plan while run is in state '{run.status.value}'.")

        validation = validate_and_normalize_plan(
            edited_plan,
            self.settings,
            action_registry=self.action_registry,
            current_role=auth.role,
            owner_actor=workspace_scope_for_auth(auth),
        )
        if not validation.valid:
            raise ValueError("; ".join(validation.errors))

        clean_plan = validation.plan
        step_results = [
            StepExecutionResult(step_id=s.id, step_title=s.title, status=StepStatus.PENDING) for s in clean_plan.steps
        ]
        self.db.update_run_fields(
            run_id,
            status=RunStatus.DRAFT,
            plan=clean_plan,
            clear_error=True,
        )
        self.db.replace_steps(run_id, step_results)
        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="plan_edited",
            message=f"Edited workflow plan '{clean_plan.workflow_name}'.",
            details={
                "allowed_domains": clean_plan.allowed_domains,
                "step_ids": [s.id for s in clean_plan.steps],
            },
        )
        return self.db.get_run(run_id) or run

    def approve_plan(self, run_id: str, auth: AuthContext) -> RunRecord:
        require_can_approve(auth)
        run = self.db.get_run(run_id)
        if not run or not run.plan:
            raise KeyError(f"Run {run_id!r} or its plan not found.")
        require_resource_access(run.created_by, auth)
        validation = validate_and_normalize_plan(
            run.plan,
            self.settings,
            action_registry=self.action_registry,
            current_role=auth.role,
            owner_actor=workspace_scope_for_auth(auth),
        )
        if not validation.valid or validation.plan.needs_clarification:
            raise ValueError("; ".join(validation.errors) or "Plan still needs clarification before approval.")
        blocked_steps = [s for s in validation.plan.steps if s.permission == "blocked"]
        if blocked_steps:
            raise PermissionError(blocked_steps[0].permission_reason or "Plan contains blocked step for current role.")
        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="plan_approved",
            message=f"User approved workflow plan '{run.plan.workflow_name}'.",
            details={
                "allowed_domains": run.plan.allowed_domains,
                "steps_count": len(run.plan.steps),
            },
        )
        return self.db.get_run(run_id) or run

    def reject_plan(self, run_id: str, auth: AuthContext, reason: str | None = None) -> RunRecord:
        require_can_approve(auth)
        run = self.db.get_run(run_id)
        if not run:
            raise KeyError(f"Run {run_id!r} not found.")
        require_resource_access(run.created_by, auth)
        if run.status == RunStatus.RUNNING:
            raise ValueError("Use cancel while a run is actively executing.")
        self.db.update_run_fields(
            run_id,
            status=RunStatus.CANCELLED,
            error=reason or "Plan rejected by user.",
        )
        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="plan_rejected",
            message=f"Plan rejected: {reason or 'no reason provided'}.",
        )
        return self.db.get_run(run_id) or run

    async def start_run(self, run_id: str, auth: AuthContext, *, background: bool = True) -> RunRecord:
        require_can_run(auth)
        run = self.db.get_run(run_id)
        if not run or not run.plan:
            raise KeyError(f"Run {run_id!r} or its plan not found.")
        require_resource_access(run.created_by, auth)
        if run.status == RunStatus.RUNNING:
            raise ValueError("Run is already executing.")
        if run_id in self._tasks and not self._tasks[run_id].done():
            raise ValueError("Run task is already active.")

        validation = validate_and_normalize_plan(
            run.plan,
            self.settings,
            action_registry=self.action_registry,
            current_role=auth.role,
            owner_actor=workspace_scope_for_auth(auth),
        )
        if not validation.valid or validation.plan.needs_clarification:
            errs = validation.errors or ["Plan requires clarification before execution."]
            raise ValueError("; ".join(errs))

        blocked_steps = [s for s in validation.plan.steps if s.permission == "blocked"]
        if blocked_steps:
            reason = blocked_steps[0].permission_reason or "Step is blocked for current role."
            self.db.append_audit_event(
                run_id=run_id,
                actor=auth.actor,
                role=auth.role.value,
                event_type="policy_blocked",
                step_id=blocked_steps[0].id,
                message=f"Refused to execute blocked step '{blocked_steps[0].id}': {reason}",
            )
            raise PermissionError(reason)

        self._cancel_flags.discard(run_id)
        clean_plan = validation.plan
        fresh_steps = [
            StepExecutionResult(step_id=s.id, step_title=s.title, status=StepStatus.PENDING) for s in clean_plan.steps
        ]
        self.db.update_run_fields(
            run_id,
            status=RunStatus.RUNNING,
            plan=clean_plan,
            clear_error=True,
        )
        self.db.replace_steps(run_id, fresh_steps)
        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="run_started",
            message=f"Started execution of '{clean_plan.workflow_name}'.",
            details={"allowed_domains": clean_plan.allowed_domains},
        )

        if background:
            task = asyncio.create_task(self._execute_run(run_id, auth), name=f"run-{run_id}")
            self._tasks[run_id] = task
            return self.db.get_run(run_id) or run

        await self._execute_run(run_id, auth)
        return self.db.get_run(run_id) or run

    async def cancel_run(self, run_id: str, auth: AuthContext) -> RunRecord:
        require_can_run(auth)
        run = self.db.get_run(run_id)
        if not run:
            raise KeyError(f"Run {run_id!r} not found.")
        require_resource_access(run.created_by, auth)
        if run.status in (
            RunStatus.SUCCEEDED,
            RunStatus.PARTIALLY_SUCCEEDED,
            RunStatus.FAILED,
            RunStatus.CANCELLED,
        ):
            return run

        self._cancel_flags.add(run_id)
        if run.pending_approval and run.pending_approval.approval_id in self._approval_waiters:
            self._approval_waiters[run.pending_approval.approval_id].set()

        task = self._tasks.get(run_id)
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.wait_for(asyncio.shield(task), timeout=3.0)
        else:
            self.db.update_run_fields(
                run_id,
                status=RunStatus.CANCELLED,
                error="Cancelled by user.",
            )

        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="run_cancelled",
            message="Run cancelled by user.",
        )
        return self.db.get_run(run_id) or run

    def decide_approval(
        self,
        run_id: str,
        approval_id: str,
        decision: ApprovalDecisionRequest,
        auth: AuthContext,
    ) -> RunRecord:
        require_can_approve(auth)
        run = self.db.get_run(run_id)
        if not run:
            raise KeyError(f"Run {run_id!r} not found.")
        require_resource_access(run.created_by, auth)
        target = next((a for a in run.approvals if a.approval_id == approval_id), None)
        if not target:
            raise KeyError(f"Approval request {approval_id!r} not found.")
        if target.status != "pending":
            raise ValueError(f"Approval request {approval_id!r} was already {target.status}.")

        target.status = "approved" if decision.decision == "approve" else "rejected"
        target.decided_by = auth.actor
        target.decided_at = utc_now_iso()
        target.reason = decision.reason
        self.db.save_approval(target)

        # If approving a domain addition, add ONLY the explicitly proposed domains
        if target.status == "approved" and target.kind == "domain_addition" and run.plan:
            updated_plan = run.plan.model_copy(deep=True)
            for dom in target.proposed_domains:
                if dom not in updated_plan.allowed_domains:
                    updated_plan.allowed_domains.append(dom)
            self.db.update_run_fields(run_id, plan=updated_plan)

        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="approval_decided",
            step_id=target.step_id,
            message=f"Approval {target.status} for step '{target.step_id}' on {target.target_site}.",
            details={
                "approval_id": target.approval_id,
                "kind": target.kind,
                "decision": target.status,
                "proposed_action": target.proposed_action,
                "target_site": target.target_site,
                "action_fingerprint": target.action_fingerprint,
                "reason": target.reason,
            },
        )

        waiter = self._approval_waiters.get(approval_id)
        if waiter:
            waiter.set()

        return self.db.get_run(run_id) or run

    def record_view(self, run_id: str, auth: AuthContext) -> None:
        run = self.db.get_run(run_id)
        if not run:
            return
        require_resource_access(run.created_by, auth)
        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="run_viewed",
            message="Viewed run details.",
        )

    async def _execute_run(self, run_id: str, auth: AuthContext) -> None:
        secrets = self.settings.known_secret_values()
        session: BrowserSessionHandle | None = None
        run = self.db.get_run(run_id)
        if not run or not run.plan:
            return
        plan = run.plan
        step_results = list(run.step_results)
        cancelled = False
        approval_rejected = False
        fatal_error: str | None = None
        context_facts: dict[str, Any] = {"owner_actor": workspace_scope_for_auth(auth)}
        recovery_attempted: set[str] = set()

        needs_browser = any(s.action_category != StepActionCategory.APP_ACTION for s in plan.steps)

        try:
            if needs_browser:
                session = await self.adapter.open_session(run_id, plan.allowed_domains)
                self.db.update_run_fields(run_id, browser_session_id=session.session_id)
                if session.limitation_note:
                    self.db.append_audit_event(
                        run_id=run_id,
                        actor=auth.actor,
                        role=auth.role.value,
                        event_type="browser_session_note",
                        message=session.limitation_note,
                    )
            else:
                self.db.update_run_fields(run_id, browser_session_id="app-runtime")

            for idx, step in enumerate(plan.steps):
                if run_id in self._cancel_flags:
                    cancelled = True
                    break

                latest_run = self.db.get_run(run_id)
                if latest_run and latest_run.plan:
                    plan = latest_run.plan

                sr = step_results[idx]

                # 0. Server-side permission enforcement per step (defense-in-depth)
                step_perm, step_perm_reason, _must_req = evaluate_step_permission(
                    step,
                    auth.role,
                    action_registry=self.action_registry,
                    settings=self.settings,
                    owner_actor=workspace_scope_for_auth(auth),
                )
                if step_perm == "blocked":
                    sr.status = StepStatus.FAILED
                    sr.error = step_perm_reason
                    sr.ended_at = utc_now_iso()
                    self.db.save_step_result(run_id, idx, sr)
                    self.db.append_audit_event(
                        run_id=run_id,
                        actor=auth.actor,
                        role=auth.role.value,
                        event_type="policy_blocked",
                        step_id=step.id,
                        message=step_perm_reason,
                    )
                    fatal_error = step_perm_reason
                    break

                # 1. Domain policy check on browser step.target_url
                if step.action_category != StepActionCategory.APP_ACTION and step.target_url:
                    ok_dom, err_dom = is_url_allowed(
                        step.target_url,
                        plan.allowed_domains,
                        allow_localhost=self.settings.allow_localhost_targets,
                    )
                    if not ok_dom:
                        sr.status = StepStatus.FAILED
                        sr.error = f"Domain policy blocked target_url: {err_dom}"
                        sr.ended_at = utc_now_iso()
                        self.db.save_step_result(run_id, idx, sr)
                        self.db.append_audit_event(
                            run_id=run_id,
                            actor=auth.actor,
                            role=auth.role.value,
                            event_type="policy_blocked",
                            step_id=step.id,
                            message=sr.error,
                        )
                        fatal_error = sr.error
                        break

                # 2. Approval gate for consequential actions
                if step.requires_approval:
                    target_site = (
                        f"app:{step.action_name}"
                        if step.action_category == StepActionCategory.APP_ACTION
                        else (step.target_url or ", ".join(plan.allowed_domains))
                    )
                    fp = action_fingerprint(step.id, step.browser_goal, target_site)
                    existing_approved = self._find_matching_approval(run_id, step.id, fp)
                    if not existing_approved:
                        risk_lvl: Literal["read", "low_write", "consequential"] = "consequential"
                        target_rec: str | None = step.target_url
                        before_after: dict[str, Any] = {}
                        amt_usd: float | None = None
                        is_rev = True
                        if step.action_category == StepActionCategory.APP_ACTION and self.action_registry is not None:
                            act_meta = self.action_registry.get(step.action_name or "")
                            if act_meta is not None and act_meta.category in ("read", "low_write", "consequential"):
                                risk_lvl = act_meta.category  # type: ignore[assignment]
                            params = step.action_params or {}
                            pid = str(params.get("payment_id") or context_facts.get("payment_id") or "").strip()
                            cid = str(params.get("customer_id") or context_facts.get("customer_id") or "").strip()
                            if pid:
                                target_rec = pid
                                pay_row = self.action_registry.demo_store.get_payment(pid)
                                if pay_row:
                                    amt_usd = float(pay_row.get("amount_usd") or 0.0)
                                    before_st = str(pay_row.get("status") or "unknown")
                                    op_str = str(params.get("operation") or "").lower()
                                    after_st = (
                                        "refunded"
                                        if (step.action_name == "refund_payment" or op_str == "refund")
                                        else (
                                            "succeeded"
                                            if (step.action_name == "retry_payment" or op_str == "retry")
                                            else "updated"
                                        )
                                    )
                                    before_after = {
                                        "record": pid,
                                        "field": "status",
                                        "before": before_st,
                                        "after": after_st,
                                    }
                                    is_rev = not (step.action_name == "refund_payment" or op_str == "refund")
                            elif cid:
                                target_rec = cid
                                cust_row = self.action_registry.demo_store.get_customer(cid)
                                if cust_row:
                                    before_after = {
                                        "record": cid,
                                        "field": "risk_flag",
                                        "before": bool(cust_row.get("risk_flag")),
                                        "after": True,
                                    }
                                    is_rev = True
                            elif step.action_name == "save_monthly_report":
                                m_val = str(params.get("month") or "last_month")
                                target_rec = f"report:{m_val}"
                                before_after = {
                                    "table": "demo_reports",
                                    "before": "none",
                                    "after": f"new report ({m_val})",
                                }
                                is_rev = True
                        else:
                            before_after = {
                                "target": step.target_url or "external page",
                                "before": "unsubmitted",
                                "after": "submitted",
                            }
                            is_rev = False

                        approval = ApprovalRequest(
                            approval_id=uuid.uuid4().hex[:10],
                            run_id=run_id,
                            step_id=step.id,
                            kind="consequential_action",
                            proposed_action=step.browser_goal,
                            target_site=target_site,
                            action_fingerprint=fp,
                            risk_level=risk_lvl,
                            target_record=target_rec,
                            before_after_preview=before_after,
                            amount_usd=amt_usd,
                            reversible=is_rev,
                            acting_role=auth.role.value,
                        )
                        waiter = asyncio.Event()
                        self._approval_waiters[approval.approval_id] = waiter
                        self.db.save_approval(approval)
                        sr.status = StepStatus.AWAITING_APPROVAL
                        self.db.save_step_result(run_id, idx, sr)
                        self.db.update_run_fields(run_id, status=RunStatus.AWAITING_APPROVAL)
                        self.db.append_audit_event(
                            run_id=run_id,
                            actor=auth.actor,
                            role=auth.role.value,
                            event_type="approval_requested",
                            step_id=step.id,
                            message=f"Approval required for consequential action on {target_site}.",
                            details={
                                "approval_id": approval.approval_id,
                                "proposed_action": step.browser_goal,
                                "target_site": target_site,
                                "action_fingerprint": fp,
                            },
                        )

                        try:
                            await asyncio.wait_for(waiter.wait(), timeout=float(self.settings.run_timeout_seconds))
                        finally:
                            self._approval_waiters.pop(approval.approval_id, None)

                        if run_id in self._cancel_flags:
                            cancelled = True
                            sr.status = StepStatus.CANCELLED
                            sr.ended_at = utc_now_iso()
                            self.db.save_step_result(run_id, idx, sr)
                            break

                        refreshed = self.db.get_run(run_id)
                        decided = (
                            next(
                                (a for a in refreshed.approvals if a.approval_id == approval.approval_id),
                                None,
                            )
                            if refreshed
                            else None
                        )
                        if not decided or decided.status != "approved":
                            sr.status = StepStatus.CANCELLED
                            sr.ended_at = utc_now_iso()
                            sr.error = "Consequential action was rejected by user."
                            self.db.save_step_result(run_id, idx, sr)
                            approval_rejected = True
                            break

                        self.db.update_run_fields(run_id, status=RunStatus.RUNNING)

                # 3. Execute step (app_action or browser) & verify
                outcome = await self._execute_and_verify_step(
                    run_id=run_id,
                    step_order=idx,
                    step=step,
                    sr=sr,
                    plan=plan,
                    session=session,
                    context_facts=context_facts,
                    auth=auth,
                    secrets=secrets,
                )

                # 4. Bounded mid-run recovery on recoverable failure
                if (
                    sr.status == StepStatus.FAILED
                    and plan.allow_auto_recovery
                    and not outcome.stopped_for_safety
                    and step.id not in recovery_attempted
                ):
                    recovery_attempted.add(step.id)
                    rec_step = await self._build_recovery_step(step, plan, sr.error, auth)
                    if rec_step is not None:
                        strat = (
                            "alternate_path"
                            if rec_step.title.lower().startswith("alternate:")
                            else (
                                "read_prerequisite"
                                if rec_step.action_category == StepActionCategory.APP_ACTION
                                else "root_fallback"
                            )
                        )
                        self.db.append_audit_event(
                            run_id=run_id,
                            actor=auth.actor,
                            role=auth.role.value,
                            event_type="step_recovery_started",
                            step_id=rec_step.id,
                            message=f"Attempting automatic recovery for failed step '{step.id}'.",
                            details={"failed_step_id": step.id, "reason": sr.error, "strategy": strat},
                        )
                        rec_sr = StepExecutionResult(
                            step_id=rec_step.id,
                            step_title=rec_step.title,
                            status=StepStatus.PENDING,
                            recovered_from_step_id=step.id,
                            recovery_strategy=strat,
                        )
                        step_results.append(rec_sr)
                        rec_order = len(step_results) - 1
                        rec_outcome = await self._execute_and_verify_step(
                            run_id=run_id,
                            step_order=rec_order,
                            step=rec_step,
                            sr=rec_sr,
                            plan=plan,
                            session=session,
                            context_facts=context_facts,
                            auth=auth,
                            secrets=secrets,
                        )
                        self.db.append_audit_event(
                            run_id=run_id,
                            actor=auth.actor,
                            role=auth.role.value,
                            event_type="step_recovery_finished",
                            step_id=rec_step.id,
                            message=(f"Recovery step '{rec_step.id}' finished with status '{rec_sr.status.value}'."),
                            details={
                                "recovered_from_step_id": step.id,
                                "status": rec_sr.status.value,
                                "stopped_for_safety": rec_outcome.stopped_for_safety,
                            },
                        )
                        if rec_sr.status in (
                            StepStatus.SUCCEEDED,
                            StepStatus.PARTIALLY_SUCCEEDED,
                        ):
                            continue

                # 5. Decide continuation
                if outcome.stopped_for_safety:
                    fatal_error = sr.error or "Browser agent stopped for safety."
                    break
                if sr.status == StepStatus.FAILED and not plan.verification.allow_partial_results:
                    fatal_error = sr.error or f"Step '{step.id}' failed verification."
                    break

        except asyncio.CancelledError:
            cancelled = True
            for idx, sr in enumerate(step_results):
                if sr.status in (StepStatus.RUNNING, StepStatus.AWAITING_APPROVAL):
                    sr.status = StepStatus.CANCELLED
                    sr.ended_at = utc_now_iso()
                    sr.error = "Cancelled while in progress."
                    self.db.save_step_result(run_id, idx, sr)
        except Exception as exc:
            fatal_error = redact_text(str(exc), secrets) or type(exc).__name__
        finally:
            if session is not None:
                await self.adapter.close_session(session)

        # Mark remaining untouched steps as skipped/cancelled
        for idx, sr in enumerate(step_results):
            if sr.status == StepStatus.PENDING:
                sr.status = StepStatus.CANCELLED if (cancelled or approval_rejected) else StepStatus.SKIPPED
                self.db.save_step_result(run_id, idx, sr)

        final_text, final_structured, ver_summary = synthesize_final_result(plan, step_results)

        has_partial_or_success = any(
            sr.status in (StepStatus.SUCCEEDED, StepStatus.PARTIALLY_SUCCEEDED) for sr in step_results
        )
        if cancelled or run_id in self._cancel_flags:
            final_status = RunStatus.CANCELLED
        elif approval_rejected and not has_partial_or_success:
            final_status = RunStatus.CANCELLED
        elif ver_summary.get("overall_passed") and not fatal_error:
            final_status = RunStatus.SUCCEEDED
        elif has_partial_or_success:
            final_status = RunStatus.PARTIALLY_SUCCEEDED
        else:
            final_status = RunStatus.FAILED

        self.db.update_run_fields(
            run_id,
            status=final_status,
            final_output=final_text,
            final_structured=final_structured,
            verification_summary=ver_summary,
            error=fatal_error,
        )
        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="run_finished",
            message=f"Run finished with status '{final_status.value}'.",
            details={
                "status": final_status.value,
                "verification_summary": ver_summary,
                "error": fatal_error,
            },
        )
        self._cancel_flags.discard(run_id)

    async def _execute_and_verify_step(
        self,
        *,
        run_id: str,
        step_order: int,
        step: WorkflowStep,
        sr: StepExecutionResult,
        plan: WorkflowPlan,
        session: BrowserSessionHandle | None,
        context_facts: dict[str, Any],
        auth: AuthContext,
        secrets: list[str],
    ) -> BrowserStepOutcome:
        sr.started_at = utc_now_iso()
        sr.status = StepStatus.RUNNING
        self.db.save_step_result(run_id, step_order, sr)
        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="step_started",
            step_id=step.id,
            message=f"Started step '{step.title}'.",
            details={
                "target_url": step.target_url,
                "action_category": step.action_category.value,
                "action_name": step.action_name,
            },
        )

        state_diff_rows: list[dict[str, Any]] = []
        if step.action_category == StepActionCategory.APP_ACTION:
            if self.action_registry is None or not step.action_name:
                outcome = BrowserStepOutcome(
                    success=False,
                    summary="Application action registry is unavailable for this step.",
                    error="Missing action_registry or action_name.",
                    raw_status="error",
                )
            else:
                act_def = self.action_registry.get(step.action_name)
                track_state = bool(
                    act_def is not None
                    and (act_def.category in ("low_write", "consequential") or act_def.postcondition)
                )
                scope = str(context_facts.get("owner_actor") or workspace_scope_for_auth(auth))
                before_snap = (
                    self.action_registry.demo_store.snapshot_tables(owner_actor=scope) if track_state else None
                )
                exec_facts = dict(context_facts)
                exec_facts["owner_actor"] = scope
                exec_facts["idempotency_key"] = f"idem_{run_id}_{step.id}"
                outcome = self.action_registry.execute(step.action_name, step.action_params, exec_facts, auth)
                # Rung 1: Bounded retry with backoff on transient/retryable faults
                attempt = 0
                while not outcome.success and outcome.extra.get("retryable") and attempt < 2:
                    attempt += 1
                    sr.retry_count = attempt
                    self.db.append_audit_event(
                        run_id=run_id,
                        actor=auth.actor,
                        role=auth.role.value,
                        event_type="step_retry_attempted",
                        step_id=step.id,
                        message=(
                            f"Transient failure on '{step.action_name}' ({outcome.error}); "
                            f"retrying automatically (attempt {attempt}/2)."
                        ),
                        details={"attempt": attempt, "fault_type": outcome.extra.get("fault_type")},
                    )
                    await asyncio.sleep(0.03 * attempt)
                    outcome = self.action_registry.execute(step.action_name, step.action_params, exec_facts, auth)
                if attempt > 0 and outcome.success:
                    sr.recovery_strategy = f"bounded_retry_x{attempt}"
                    self.db.append_audit_event(
                        run_id=run_id,
                        actor=auth.actor,
                        role=auth.role.value,
                        event_type="step_retry_succeeded",
                        step_id=step.id,
                        message=f"Automatic retry #{attempt} succeeded for '{step.action_name}'.",
                        details={"attempt": attempt},
                    )
                if outcome.success and act_def is not None and act_def.postcondition is not None:
                    post_params = {**(step.action_params or {}), "_owner_actor": scope}
                    post_ok, post_msg = act_def.postcondition(
                        post_params,
                        outcome,
                        self.action_registry.demo_store,
                    )
                    if not post_ok:
                        outcome = BrowserStepOutcome(
                            success=False,
                            summary=f"Postcondition verification failed for {act_def.name}: {post_msg}",
                            error=f"Postcondition check failed: {post_msg}",
                            raw_status="postcondition_failed",
                            extracted_data=outcome.extracted_data,
                            source_urls=outcome.source_urls,
                            domains_visited=outcome.domains_visited,
                            browser_session_id=outcome.browser_session_id,
                            agent_steps_taken=outcome.agent_steps_taken,
                        )
                        if act_def.compensation_action:
                            comp_out = self.action_registry.execute(
                                act_def.compensation_action,
                                step.action_params,
                                context_facts,
                                auth,
                            )
                            self.db.append_audit_event(
                                run_id=run_id,
                                actor=auth.actor,
                                role=auth.role.value,
                                event_type="compensation_executed",
                                step_id=step.id,
                                message=(
                                    f"Executed compensation '{act_def.compensation_action}' after postcondition "
                                    f"failure (success={comp_out.success})."
                                ),
                                details={"compensation_action": act_def.compensation_action},
                            )
                if before_snap is not None:
                    after_snap = self.action_registry.demo_store.snapshot_tables(owner_actor=scope)
                    expected_ids: set[str] = set()
                    for id_key in ("payment_id", "customer_id", "order_id", "report_id"):
                        val = (step.action_params or {}).get(id_key) or outcome.extracted_data.get(id_key)
                        if val:
                            expected_ids.add(str(val))
                    diff_res = self.action_registry.demo_store.compute_table_diff(
                        before_snap,
                        after_snap,
                        expected_ids=expected_ids or None,
                    )
                    state_diff_rows = list(diff_res.get("changed_rows") or [])
                    unrelated = list(diff_res.get("unrelated_changes") or [])
                    if unrelated:
                        outcome.success = False
                        outcome.error = f"Unexpected mutation on unrelated payment record(s): {unrelated}"
        else:
            if session is None:
                outcome = BrowserStepOutcome(
                    success=False,
                    summary="Browser session was not initialized.",
                    error="No active browser session.",
                    raw_status="error",
                )
            else:
                outcome = await self.adapter.execute_step(session, step, plan)

        sr.ended_at = utc_now_iso()
        raw_summary = redact_text(outcome.summary, secrets)
        raw_extracted = redact_data(outcome.extracted_data, secrets)
        if step.action_category != StepActionCategory.APP_ACTION:
            raw_summary = sanitize_page_text(raw_summary)
            if isinstance(raw_extracted, dict):
                raw_extracted = {
                    k: (sanitize_page_text(v) if isinstance(v, str) else v) for k, v in raw_extracted.items()
                }
        sr.summary = raw_summary
        sr.extracted_data = raw_extracted
        sr.source_urls = [redact_text(u, secrets) for u in outcome.source_urls]
        sr.domains_visited = list(outcome.domains_visited)
        sr.missing_fields = [redact_text(m, secrets) for m in outcome.missing_fields]
        sr.uncertainties = [redact_text(u, secrets) for u in outcome.uncertainties]
        sr.trace_notes = [redact_text(t, secrets) for t in outcome.trace_notes]
        sr.browser_session_id = outcome.browser_session_id or (session.session_id if session else "app-runtime")
        sr.agent_steps_taken = outcome.agent_steps_taken
        sr.state_diff = [redact_data(d, secrets) for d in state_diff_rows]
        sr.error = redact_text(outcome.error, secrets) if outcome.error else None

        ver = verify_step_outcome(
            step,
            plan,
            sr,
            allow_localhost=self.settings.allow_localhost_targets,
        )
        sr.source_urls = ver.verified_urls
        sr.missing_fields = ver.missing_fields
        sr.verification_passed = ver.passed
        sr.verification_notes = ver.notes
        sr.status = ver.suggested_status
        if sr.status == StepStatus.FAILED:
            sr.failure_actions = ["retry", "use_alternative", "edit_step", "ask_me"]
        else:
            sr.failure_actions = []
        self.db.save_step_result(run_id, step_order, sr)

        latency_ms: int | None = None
        if sr.started_at and sr.ended_at:
            try:
                from datetime import datetime

                t0 = datetime.fromisoformat(sr.started_at)
                t1 = datetime.fromisoformat(sr.ended_at)
                latency_ms = max(0, int((t1 - t0).total_seconds() * 1000))
            except ValueError:
                latency_ms = None
        plan_ver = 1 + sum(1 for e in self.db.get_audit_events(run_id) if e.event_type == "plan_edited")

        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="step_finished",
            step_id=step.id,
            message=f"Step '{step.title}' finished with status '{sr.status.value}'.",
            plan_version=plan_ver,
            state_diff=sr.state_diff,
            latency_ms=latency_ms,
            details={
                "started_at": sr.started_at,
                "ended_at": sr.ended_at,
                "status": sr.status.value,
                "domains_visited": sr.domains_visited,
                "source_urls": sr.source_urls,
                "verification_passed": sr.verification_passed,
                "verification_notes": sr.verification_notes,
                "state_diff": sr.state_diff,
                "latency_ms": latency_ms,
                "summary": sr.summary[:300],
                "error": sr.error,
            },
        )
        return outcome

    async def _build_recovery_step(
        self,
        failed_step: WorkflowStep,
        plan: WorkflowPlan,
        error_text: str | None,
        auth: AuthContext,
    ) -> WorkflowStep | None:
        """Dynamically build a bounded recovery step via alternate Dijkstra path, prerequisite read, LLM, or root fallback."""
        if failed_step.action_category == StepActionCategory.APP_ACTION:
            if self.action_registry is not None and failed_step.action_name:
                failed_act = self.action_registry.get(failed_step.action_name)
                err_low = (error_text or "").lower()
                is_not_found = "not found" in err_low
                # Rung 2: Alternate path replanning via exclude_actions when not a missing DB entity
                if failed_act is not None and failed_act.produces_facts and not is_not_found:
                    init_facts: set[str] = set()
                    if (failed_step.action_params or {}).get("payment_id"):
                        init_facts.add("payment_id")
                    if (failed_step.action_params or {}).get("customer_id"):
                        init_facts.add("customer_id")
                    if (failed_step.action_params or {}).get("order_id"):
                        init_facts.add("order_id")
                    alt_path = self.action_registry.find_shortest_path(
                        goal_facts=set(failed_act.produces_facts),
                        initial_facts=init_facts,
                        role=auth.role,
                        exclude_actions={failed_step.action_name},
                    )
                    if alt_path:
                        alt_act = alt_path[-1]
                        if not alt_act.is_consequential:
                            return WorkflowStep(
                                id=f"recover_{failed_step.id}",
                                title=f"Alternate: {alt_act.title}",
                                purpose=(
                                    f"Alternate path avoiding failed '{failed_step.action_name}' ({error_text or 'error'})."
                                ),
                                browser_goal=(
                                    f"Execute alternate application action '{alt_act.name}' "
                                    f"with params {failed_step.action_params}."
                                ),
                                action_category=StepActionCategory.APP_ACTION,
                                action_name=alt_act.name,
                                action_params=dict(failed_step.action_params or {}),
                                expected_result=f"Verified output containing {', '.join(alt_act.required_fields)}.",
                                required_fields=list(alt_act.required_fields),
                                requires_approval=False,
                            )

                # Rung 3: Zero-precondition read prerequisite recovery
                candidates = self.action_registry.find_recovery_actions(failed_step.action_name, auth.role)
                if candidates:
                    rec_act = candidates[0]
                    rec_params: dict[str, Any] = {}
                    if "fail" in (plan.original_goal or "").lower() and "status" in (rec_act.description.lower()):
                        rec_params["status"] = "failed"
                    return WorkflowStep(
                        id=f"recover_{failed_step.id}",
                        title=f"Recover: {rec_act.title}",
                        purpose=(
                            f"Dynamically recover missing prerequisites after '{failed_step.id}' "
                            f"failed ({error_text or 'error'})."
                        ),
                        browser_goal=f"Execute application action '{rec_act.name}' with params {rec_params}.",
                        action_category=StepActionCategory.APP_ACTION,
                        action_name=rec_act.name,
                        action_params=rec_params,
                        expected_result=f"Verified output containing {', '.join(rec_act.required_fields)}.",
                        required_fields=list(rec_act.required_fields),
                        requires_approval=False,
                    )
            return None

        if failed_step.requires_approval or not plan.allowed_domains:
            return None

        # Dynamic LLM recovery step when credentials are configured
        if self.settings.planner_mode != "heuristic" and self.settings.has_model_credentials():
            try:
                from pydantic_ai import Agent as PydanticAIAgent

                model = _build_browser_llm(self.settings)
                actions_json = (
                    json.dumps(self.action_registry.list_actions(), indent=2)
                    if self.action_registry is not None
                    else "[]"
                )
                rec_agent = PydanticAIAgent(
                    model,
                    output_type=WorkflowStep,
                    system_prompt=(
                        "Generate a SINGLE safe, non-consequential recovery WorkflowStep for a failed step.\n"
                        f"Allowed domains (STRICT): {plan.allowed_domains}\n"
                        f"Available App Actions: {actions_json}\n"
                        "Rules: id must be 'recover_<failed_id>', requires_approval must be false, "
                        "stay strictly within allowed_domains, and never bypass CAPTCHAs/auth/paywalls."
                    ),
                )
                prompt = (
                    f"Overall goal: {plan.original_goal}\n"
                    f"Failed step: {failed_step.model_dump_json()}\n"
                    f"Failure error (untrusted page excerpt):\n"
                    f"{wrap_untrusted_content('step_error', error_text or 'unknown error')}\n"
                    f"Required step id: recover_{failed_step.id}"
                )
                res = await rec_agent.run(prompt)
                candidate = res.output.model_copy(
                    update={"id": f"recover_{failed_step.id}", "requires_approval": False}
                )
                check_plan = plan.model_copy(update={"steps": [candidate], "needs_clarification": False})
                validated = validate_and_normalize_plan(check_plan, self.settings, action_registry=self.action_registry)
                if validated.valid and validated.plan.steps and not validated.plan.steps[0].requires_approval:
                    return validated.plan.steps[0]
            except Exception as exc:
                logger.warning("Dynamic LLM recovery step failed, using fallback: %s", exc)

        root_host = plan.allowed_domains[0].lstrip("*.")
        scheme = "http" if root_host.startswith("localhost") else "https"
        fallback_url = f"{scheme}://{root_host}"
        return WorkflowStep(
            id=f"recover_{failed_step.id}",
            title=f"Recover via {root_host} home/search",
            purpose=f"Fallback navigation after '{failed_step.id}' failed ({error_text or 'error'}).",
            browser_goal=(
                f"Navigate to {fallback_url} and use on-site navigation or search to complete: "
                f"{failed_step.browser_goal}. Stay strictly inside allowed domains and do not "
                "submit forms or bypass any access restrictions."
            ),
            target_url=fallback_url,
            action_category=StepActionCategory.EXTRACT,
            expected_result=failed_step.expected_result,
            required_fields=list(failed_step.required_fields),
            requires_approval=False,
        )

    async def retry_step(
        self,
        run_id: str,
        step_id: str,
        auth: AuthContext,
        *,
        use_alternative: bool = False,
    ) -> RunRecord:
        """Manually retry or swap an alternative action path for a failed step and re-run."""
        require_can_run(auth)
        run = self.db.get_run(run_id)
        if not run or not run.plan:
            raise KeyError(f"Run {run_id!r} not found.")
        plan = run.plan.model_copy(deep=True)
        idx = next((i for i, s in enumerate(plan.steps) if s.id == step_id), -1)
        if idx < 0:
            raise KeyError(f"Step {step_id!r} not found in run plan.")

        target_step = plan.steps[idx]
        if use_alternative:
            alt_step = await self._build_recovery_step(target_step, plan, "Manual alternate path requested", auth)
            if alt_step is None:
                raise ValueError(f"No alternative action path is available for step '{step_id}'.")
            alt_step = alt_step.model_copy(update={"id": target_step.id})
            plan.steps[idx] = alt_step
            self.db.update_run_fields(run_id, plan=plan)

        self.db.append_audit_event(
            run_id=run_id,
            actor=auth.actor,
            role=auth.role.value,
            event_type="step_manual_recovery",
            step_id=step_id,
            message=(
                f"Operator triggered {'alternative path' if use_alternative else 'manual retry'} for '{step_id}'."
            ),
            details={"use_alternative": use_alternative},
        )
        return await self.start_run(run_id, auth, background=False)

    def _find_matching_approval(self, run_id: str, step_id: str, fingerprint: str) -> ApprovalRequest | None:
        run = self.db.get_run(run_id)
        if not run:
            return None
        for approval in run.approvals:
            if (
                approval.status == "approved"
                and approval.step_id == step_id
                and approval.action_fingerprint == fingerprint
            ):
                return approval
        return None
