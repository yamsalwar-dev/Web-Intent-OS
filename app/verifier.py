from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.models import (
    OutputFormat,
    StepActionCategory,
    StepExecutionResult,
    StepStatus,
    WorkflowPlan,
    WorkflowStep,
)
from app.security import is_url_allowed


@dataclass
class StepVerificationOutcome:
    passed: bool
    partial: bool
    missing_fields: list[str]
    notes: list[str]
    suggested_status: StepStatus
    verified_urls: list[str]


def verify_step_outcome(
    step: WorkflowStep,
    plan: WorkflowPlan,
    result: StepExecutionResult,
    *,
    allow_localhost: bool = False,
) -> StepVerificationOutcome:
    """Verify a step's execution evidence against expected fields, source URLs, and domain rules."""
    notes: list[str] = []
    missing = list(result.missing_fields)

    if result.status == StepStatus.CANCELLED:
        return StepVerificationOutcome(
            passed=False,
            partial=False,
            missing_fields=missing,
            notes=["Step was cancelled."],
            suggested_status=StepStatus.CANCELLED,
            verified_urls=[],
        )

    if result.error and not result.extracted_data and not result.source_urls:
        return StepVerificationOutcome(
            passed=False,
            partial=False,
            missing_fields=missing,
            notes=[f"Step failed with error: {result.error}"],
            suggested_status=StepStatus.FAILED,
            verified_urls=[],
        )

    # Filter and verify source URLs against allowed_domains (app:// allowed for APP_ACTION steps)
    valid_urls: list[str] = []
    for url in result.source_urls:
        if step.action_category == StepActionCategory.APP_ACTION and url.startswith("app://"):
            if url not in valid_urls:
                valid_urls.append(url)
            continue
        ok, err = is_url_allowed(url, plan.allowed_domains, allow_localhost=allow_localhost)
        if ok:
            if url not in valid_urls:
                valid_urls.append(url)
        else:
            notes.append(f"Excluded disallowed/unsafe source URL {url!r}: {err}")

    if plan.verification.require_source_urls and not valid_urls:
        notes.append("Missing verified source URL within allowed domains.")
        if "source_urls" not in missing:
            missing.append("source_urls")

    # Check required fields against extracted_data keys or summary
    extracted_lower = {k.lower(): v for k, v in result.extracted_data.items() if v not in (None, "", [])}
    for req in step.required_fields:
        req_low = req.lower()
        if req_low == "source_urls":
            continue
        if req_low not in extracted_lower:
            # Also check if any key contains the required token
            if not any(req_low in k for k in extracted_lower):
                if req not in missing:
                    missing.append(req)
                notes.append(f"Missing required evidence field: {req}")

    if not result.summary.strip() and not extracted_lower:
        notes.append("Step returned empty summary and no structured evidence.")

    if result.uncertainties:
        notes.extend(f"Uncertainty: {u}" for u in result.uncertainties)

    has_some_evidence = bool(result.summary.strip() or extracted_lower or valid_urls)
    passed = (
        not result.error
        and has_some_evidence
        and (not plan.verification.require_source_urls or bool(valid_urls))
        and not missing
        and not result.uncertainties
    )

    if passed:
        notes.append("All required evidence and source URLs verified.")
        return StepVerificationOutcome(
            passed=True,
            partial=False,
            missing_fields=[],
            notes=notes,
            suggested_status=StepStatus.SUCCEEDED,
            verified_urls=valid_urls,
        )

    if result.error and ("postcondition" in result.error.lower() or "unexpected mutation" in result.error.lower()):
        notes.append(f"State integrity check failed: {result.error}")
        return StepVerificationOutcome(
            passed=False,
            partial=False,
            missing_fields=missing,
            notes=notes,
            suggested_status=StepStatus.FAILED,
            verified_urls=valid_urls,
        )

    if has_some_evidence and plan.verification.allow_partial_results:
        return StepVerificationOutcome(
            passed=False,
            partial=True,
            missing_fields=missing,
            notes=notes or ["Partial evidence collected; some expected items are missing or uncertain."],
            suggested_status=StepStatus.PARTIALLY_SUCCEEDED,
            verified_urls=valid_urls,
        )

    return StepVerificationOutcome(
        passed=False,
        partial=False,
        missing_fields=missing,
        notes=notes or ["Verification failed."],
        suggested_status=StepStatus.FAILED,
        verified_urls=valid_urls,
    )


def synthesize_final_result(
    plan: WorkflowPlan, step_results: list[StepExecutionResult]
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Build verified final output and workflow verification summary without fabricating missing data."""
    succeeded_steps = [s for s in step_results if s.status == StepStatus.SUCCEEDED]
    partial_steps = [s for s in step_results if s.status == StepStatus.PARTIALLY_SUCCEEDED]
    failed_steps = [s for s in step_results if s.status == StepStatus.FAILED]
    cancelled_steps = [s for s in step_results if s.status == StepStatus.CANCELLED]

    recovered_steps = [s for s in step_results if s.recovered_from_step_id]

    all_urls: list[str] = []
    all_missing: list[str] = []
    all_uncertainties: list[str] = []
    rows: list[dict[str, Any]] = []

    for sr in step_results:
        for u in sr.source_urls:
            if u not in all_urls:
                all_urls.append(u)
        for m in sr.missing_fields:
            label = f"{sr.step_id}:{m}"
            if label not in all_missing:
                all_missing.append(label)
        for unc in sr.uncertainties:
            all_uncertainties.append(f"{sr.step_id}: {unc}")

        rows.append(
            {
                "step_id": sr.step_id,
                "title": sr.step_title,
                "status": sr.status.value,
                "summary": sr.summary or "Unavailable",
                "evidence": sr.extracted_data,
                "source_urls": sr.source_urls,
                "missing_fields": sr.missing_fields,
                "uncertainties": sr.uncertainties,
                "recovered_from_step_id": sr.recovered_from_step_id,
            }
        )

    overall_passed = (
        len(step_results) > 0
        and len(succeeded_steps) == len(plan.steps)
        and not failed_steps
        and not cancelled_steps
        and (not plan.verification.require_source_urls or bool(all_urls))
    )

    verification_summary = {
        "overall_passed": overall_passed,
        "completion_criteria": plan.verification.completion_criteria,
        "steps_total": len(plan.steps),
        "steps_succeeded": len(succeeded_steps),
        "steps_partially_succeeded": len(partial_steps),
        "steps_failed": len(failed_steps),
        "steps_cancelled": len(cancelled_steps),
        "steps_recovered": len(recovered_steps),
        "verified_source_urls": all_urls,
        "missing_items": all_missing,
        "uncertainties": all_uncertainties,
    }

    structured = {
        "workflow_name": plan.workflow_name,
        "goal": plan.original_goal,
        "rows": rows,
        "verification": verification_summary,
    }

    if plan.output_format == OutputFormat.JSON:
        return json.dumps(structured, indent=2), structured, verification_summary

    lines: list[str] = [f"# {plan.workflow_name}", ""]
    if plan.output_format == OutputFormat.TABLE_AND_SUMMARY:
        lines.extend(
            [
                "| Step / Item | Status | Collected Evidence | Source URLs | Gaps / Uncertainties |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for r in rows:
            ev_parts = [f"{k}: {v}" for k, v in r["evidence"].items()]
            ev_text = "; ".join(ev_parts) if ev_parts else (r["summary"] or "Unavailable")
            ev_text = ev_text.replace("|", "\\|").replace("\n", " ")
            urls_text = ", ".join(r["source_urls"]) if r["source_urls"] else "Unavailable"
            gaps = [*r["missing_fields"], *r["uncertainties"]]
            gaps_text = "; ".join(gaps).replace("|", "\\|") if gaps else "None"
            title_safe = str(r["title"] or r["step_id"]).replace("|", "\\|")
            lines.append(f"| {title_safe} | {r['status']} | {ev_text} | {urls_text} | {gaps_text} |")
        lines.append("")

    lines.append("## Verified Summary")
    for r in rows:
        lines.append(f"- **{r['title'] or r['step_id']}** ({r['status']}): {r['summary']}")
        if r["evidence"]:
            for k, v in r["evidence"].items():
                lines.append(f"  - {k}: {v}")
        if r["source_urls"]:
            lines.append(f"  - Sources: {', '.join(r['source_urls'])}")
        else:
            lines.append("  - Sources: Unavailable (not verified)")
        if r["missing_fields"]:
            lines.append(f"  - Missing fields: {', '.join(r['missing_fields'])}")
        if r["uncertainties"]:
            lines.append(f"  - Uncertainties: {'; '.join(r['uncertainties'])}")

    if all_missing or all_uncertainties or failed_steps or partial_steps:
        lines.append("")
        lines.append("## Verification Caveats")
        lines.append(
            "Some requested information could not be fully verified or was unavailable; "
            "no missing values were fabricated."
        )

    return "\n".join(lines), structured, verification_summary
