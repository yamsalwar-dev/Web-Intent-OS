from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.config import Settings
from app.models import (
    ClarificationOption,
    ClarificationRequest,
    Role,
    StepActionCategory,
    WorkflowPlan,
)

if TYPE_CHECKING:
    from app.action_registry import ActionRegistry
from app.security import (
    domain_from_url,
    evaluate_step_permission,
    is_url_allowed,
    normalize_domain_pattern,
    text_implies_consequential_action,
    text_requests_bypass,
    validate_url,
)

_STEP_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


@dataclass
class ValidationResult:
    valid: bool
    errors: list[str]
    plan: WorkflowPlan


def validate_and_normalize_plan(
    plan: WorkflowPlan,
    settings: Settings,
    *,
    action_registry: ActionRegistry | None = None,
    current_role: Role | None = None,
    owner_actor: str = "workspace",
) -> ValidationResult:
    """Validate planner or user-edited WorkflowPlan against safety, schema, and policy rules."""
    errors: list[str] = []
    data = plan.model_copy(deep=True)

    if not data.workflow_name.strip():
        errors.append("Workflow name is required.")
    if not data.original_goal.strip():
        errors.append("Original goal is required.")

    if text_requests_bypass(data.original_goal) or text_requests_bypass(data.workflow_name):
        errors.append(
            "Workflow goal requests bypassing CAPTCHAs, authentication, paywalls, or rate limits, which is prohibited."
        )
    if re.search(r"(?:^|\s)(?:file://|javascript:|data:)", data.original_goal, re.IGNORECASE):
        errors.append("Disallowed unsafe URI scheme (file://, javascript:, data:) requested in workflow goal.")

    # Validate starting URL
    if data.starting_url:
        data.starting_url = data.starting_url.strip()
        ok, err = validate_url(data.starting_url, allow_localhost=settings.allow_localhost_targets)
        if not ok:
            errors.append(f"Invalid starting_url: {err}")

    # Normalize allowed domains
    normalized_domains: list[str] = []
    for raw_domain in data.allowed_domains:
        try:
            norm = normalize_domain_pattern(raw_domain, allow_localhost=settings.allow_localhost_targets)
            if norm not in normalized_domains:
                normalized_domains.append(norm)
        except ValueError as exc:
            errors.append(f"Invalid allowed_domains entry {raw_domain!r}: {exc}")

    if data.starting_url:
        derived = domain_from_url(data.starting_url)
        if derived:
            try:
                derived_norm = normalize_domain_pattern(derived, allow_localhost=settings.allow_localhost_targets)
            except ValueError as exc:
                derived_norm = ""
                if not normalized_domains:
                    errors.append(f"Could not derive allowed domain from starting_url: {exc}")

            if derived_norm:
                if not normalized_domains:
                    normalized_domains.append(derived_norm)
                elif not is_url_allowed(
                    data.starting_url,
                    normalized_domains,
                    allow_localhost=settings.allow_localhost_targets,
                )[0]:
                    # If starting_url is a subdomain of an explicitly allowed parent domain
                    # (e.g. app.example.com under example.com), allow that exact stated host
                    # so both validator and Browser(allowed_domains=...) permit it.
                    derived_host = derived_norm.split(":", 1)[0]
                    is_child_of_allowed = any(
                        derived_host.endswith(f".{pat.split(':', 1)[0].lstrip('*.')}") for pat in normalized_domains
                    )
                    if is_child_of_allowed and derived_norm not in normalized_domains:
                        normalized_domains.append(derived_norm)

    data.allowed_domains = normalized_domains

    if data.starting_url and data.allowed_domains:
        ok, err = is_url_allowed(
            data.starting_url,
            data.allowed_domains,
            allow_localhost=settings.allow_localhost_targets,
        )
        if not ok:
            errors.append(f"starting_url violates allowed_domains policy: {err}")

    if not data.verification.completion_criteria.strip():
        errors.append("Verification completion_criteria must not be empty.")

    if data.needs_clarification:
        if not data.clarifying_questions:
            errors.append("Plan marked needs_clarification=true must include clarifying_questions.")
        # Sanitize suggested_sites so unsafe/internal domains are never proposed to users
        safe_suggestions = []
        seen_sugg: set[str] = set()
        for sugg in data.suggested_sites:
            try:
                norm_dom = normalize_domain_pattern(sugg.domain, allow_localhost=settings.allow_localhost_targets)
            except ValueError:
                continue
            if norm_dom in seen_sugg:
                continue
            seen_sugg.add(norm_dom)
            s_url = sugg.starting_url
            if s_url:
                ok_url, _ = validate_url(s_url, allow_localhost=settings.allow_localhost_targets)
                if not ok_url:
                    s_url = None
            safe_suggestions.append(sugg.model_copy(update={"domain": norm_dom, "starting_url": s_url}))
        data.suggested_sites = safe_suggestions[:8]
        if data.clarification is not None and data.clarification.kind == "site":
            allowed_sugg_domains = {s.domain for s in data.suggested_sites}
            data.clarification = ClarificationRequest(
                kind="site",
                question=data.clarification.question,
                options=[
                    ClarificationOption(
                        label=f"{s.label} ({s.domain})",
                        value=s.domain,
                        description=s.reason,
                    )
                    for s in data.suggested_sites
                    if s.domain in allowed_sugg_domains
                ],
            )
        return ValidationResult(valid=len(errors) == 0, errors=errors, plan=data)

    if not data.steps:
        errors.append("Workflow plan must contain at least 1 step.")
    elif len(data.steps) > settings.max_workflow_steps:
        errors.append(f"Workflow plan has {len(data.steps)} steps, exceeding limit of {settings.max_workflow_steps}.")

    has_browser_steps = any(s.action_category != StepActionCategory.APP_ACTION for s in data.steps)
    if has_browser_steps and not settings.enable_browser_connector:
        errors.append("External browser connector is disabled (ENABLE_BROWSER_CONNECTOR=false).")
    if has_browser_steps and not data.allowed_domains:
        errors.append("Workflow plan must specify at least one allowed domain before saving or running.")

    seen_ids: set[str] = set()
    for idx, step in enumerate(data.steps, start=1):
        if not _STEP_ID_RE.match(step.id):
            errors.append(f"Step #{idx} has invalid id {step.id!r}; use 1-64 alphanumeric, '-' or '_' chars.")
        if step.id in seen_ids:
            errors.append(f"Duplicate step id {step.id!r}.")
        seen_ids.add(step.id)

        if not step.title.strip():
            errors.append(f"Step {step.id} is missing a title.")
        if not step.purpose.strip():
            errors.append(f"Step {step.id} is missing a purpose.")
        if not step.browser_goal.strip():
            errors.append(f"Step {step.id} is missing a browser_goal.")
        if not step.expected_result.strip():
            errors.append(f"Step {step.id} is missing an expected_result.")

        combined_step_text = f"{step.title} {step.purpose} {step.browser_goal}"
        if text_requests_bypass(combined_step_text):
            errors.append(f"Step {step.id} requests bypassing CAPTCHAs, paywalls, auth, or rate limits.")

        if step.target_url:
            step.target_url = step.target_url.strip()
            ok, err = validate_url(step.target_url, allow_localhost=settings.allow_localhost_targets)
            if not ok:
                errors.append(f"Step {step.id} target_url is unsafe: {err}")
            elif data.allowed_domains:
                ok_dom, err_dom = is_url_allowed(
                    step.target_url,
                    data.allowed_domains,
                    allow_localhost=settings.allow_localhost_targets,
                )
                if not ok_dom:
                    errors.append(f"Step {step.id} target_url violates allowed_domains: {err_dom}")

        if step.action_category == StepActionCategory.APP_ACTION:
            if not step.action_name or not step.action_name.strip():
                errors.append(f"Step {step.id} is an app_action step and must specify action_name.")
            elif action_registry is not None:
                registered = action_registry.get(step.action_name.strip())
                if registered is None:
                    errors.append(f"Step {step.id} references unknown action_name {step.action_name!r}.")
                elif registered.is_consequential:
                    step.requires_approval = True
                    if not step.approval_reason:
                        step.approval_reason = registered.approval_reason or (
                            "Application state mutation requires explicit user approval."
                        )
        elif step.action_category == StepActionCategory.CONSEQUENTIAL or text_implies_consequential_action(
            combined_step_text
        ):
            step.requires_approval = True
            if not step.approval_reason:
                step.approval_reason = (
                    "Action may create external side effects (form submission, account/order "
                    "mutation, or messaging) and requires explicit user approval."
                )

        # Evaluate server-side action permissions against active role (never trust client-sent flags)
        eval_role = current_role or Role(settings.default_local_role)
        perm, perm_reason, must_req = evaluate_step_permission(
            step,
            eval_role,
            action_registry=action_registry,
            settings=settings,
            owner_actor=owner_actor,
        )
        step.permission = perm  # type: ignore[assignment]
        step.permission_reason = perm_reason
        if must_req:
            step.requires_approval = True
        if perm == "blocked" and not step.approval_reason:
            step.approval_reason = perm_reason

    return ValidationResult(valid=len(errors) == 0, errors=errors, plan=data)
