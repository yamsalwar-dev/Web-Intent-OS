from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class Role(StrEnum):
    OWNER = "owner"
    OPERATOR = "operator"
    VIEWER = "viewer"


class RunStatus(StrEnum):
    DRAFT = "draft"
    AWAITING_APPROVAL = "awaiting_approval"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIALLY_SUCCEEDED = "partially_succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepStatus(StrEnum):
    PENDING = "pending"
    AWAITING_APPROVAL = "awaiting_approval"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIALLY_SUCCEEDED = "partially_succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class StepActionCategory(StrEnum):
    NAVIGATE = "navigate"
    READ_ONLY = "read_only"
    EXTRACT = "extract"
    FORM_INPUT = "form_input"
    CONSEQUENTIAL = "consequential"
    APP_ACTION = "app_action"


class OutputFormat(StrEnum):
    MARKDOWN = "markdown"
    TABLE_AND_SUMMARY = "table_and_summary"
    JSON = "json"
    TEXT = "text"


class WorkflowStep(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=140)
    purpose: str = Field(..., min_length=1, max_length=400)
    browser_goal: str = Field(..., min_length=1, max_length=1200)
    target_url: str | None = Field(default=None, max_length=2000)
    action_category: StepActionCategory = StepActionCategory.READ_ONLY
    action_name: str | None = Field(default=None, max_length=100)
    action_params: dict[str, Any] = Field(default_factory=dict)
    expected_result: str = Field(..., min_length=1, max_length=500)
    required_fields: list[str] = Field(default_factory=list)
    requires_approval: bool = False
    approval_reason: str | None = Field(default=None, max_length=300)
    permission: Literal["allowed", "needs_approval", "blocked"] = "allowed"
    permission_reason: str | None = Field(default=None, max_length=400)


class VerificationRule(BaseModel):
    require_source_urls: bool = True
    expected_entities: list[str] = Field(default_factory=list)
    required_evidence_keys: list[str] = Field(default_factory=list)
    allow_partial_results: bool = True
    completion_criteria: str = Field(..., min_length=1, max_length=600)


class SiteSuggestion(BaseModel):
    domain: str = Field(..., min_length=1, max_length=255)
    label: str = Field(..., min_length=1, max_length=100)
    reason: str = Field(..., min_length=1, max_length=240)
    starting_url: str | None = Field(default=None, max_length=2000)


class IntentFrame(BaseModel):
    goal_type: str = "unknown"
    entities: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    missing_slots: list[str] = Field(default_factory=list)


class ClarificationOption(BaseModel):
    label: str = Field(..., min_length=1, max_length=160)
    value: str = Field(..., min_length=1, max_length=300)
    description: str = ""


class ClarificationRequest(BaseModel):
    kind: Literal["site", "parameter", "entity", "ambiguity"]
    question: str = Field(..., min_length=1, max_length=400)
    options: list[ClarificationOption] = Field(default_factory=list)


class PathAlternative(BaseModel):
    actions: list[str] = Field(default_factory=list)
    total_cost: int = 0
    reason: str = ""


class SkippedStepNote(BaseModel):
    action: str
    reason: str


class StepReasonNote(BaseModel):
    action: str
    reason: str


class PathExplanation(BaseModel):
    chosen_path: list[str] = Field(default_factory=list)
    total_cost: int = 0
    alternatives: list[PathAlternative] = Field(default_factory=list)
    skipped_steps: list[SkippedStepNote] = Field(default_factory=list)
    step_reasons: list[StepReasonNote] = Field(default_factory=list)


class WorkflowPlan(BaseModel):
    workflow_name: str = Field(..., min_length=1, max_length=160)
    original_goal: str = Field(..., min_length=1, max_length=2000)
    starting_url: str | None = Field(default=None, max_length=2000)
    allowed_domains: list[str] = Field(default_factory=list)
    output_format: OutputFormat = OutputFormat.MARKDOWN
    planning_strategy: Literal["browser_workflow", "shortest_action_graph", "hybrid"] = "browser_workflow"
    allow_auto_recovery: bool = True
    steps: list[WorkflowStep] = Field(default_factory=list)
    verification: VerificationRule
    needs_clarification: bool = False
    clarifying_questions: list[str] = Field(default_factory=list)
    suggested_sites: list[SiteSuggestion] = Field(default_factory=list)
    intent_frame: IntentFrame | None = None
    clarification: ClarificationRequest | None = None
    explanation: PathExplanation | None = None
    safety_notes: list[str] = Field(default_factory=list)


class StepExecutionResult(BaseModel):
    step_id: str
    step_title: str = ""
    status: StepStatus = StepStatus.PENDING
    started_at: str | None = None
    ended_at: str | None = None
    summary: str = ""
    extracted_data: dict[str, Any] = Field(default_factory=dict)
    source_urls: list[str] = Field(default_factory=list)
    domains_visited: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    trace_notes: list[str] = Field(default_factory=list)
    browser_session_id: str | None = None
    agent_steps_taken: int = 0
    verification_passed: bool = False
    verification_notes: list[str] = Field(default_factory=list)
    recovered_from_step_id: str | None = None
    retry_count: int = 0
    recovery_strategy: str | None = None
    failure_actions: list[str] = Field(default_factory=list)
    state_diff: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None


class ApprovalRequest(BaseModel):
    approval_id: str
    run_id: str
    step_id: str
    kind: Literal["consequential_action", "domain_addition"]
    proposed_action: str
    target_site: str
    action_fingerprint: str
    proposed_domains: list[str] = Field(default_factory=list)
    risk_level: Literal["read", "low_write", "consequential"] = "consequential"
    target_record: str | None = None
    before_after_preview: dict[str, Any] = Field(default_factory=dict)
    amount_usd: float | None = None
    reversible: bool = True
    acting_role: str | None = None
    status: Literal["pending", "approved", "rejected"] = "pending"
    decided_by: str | None = None
    decided_at: str | None = None
    reason: str | None = None


class AuditEvent(BaseModel):
    id: int | None = None
    run_id: str
    timestamp: str = Field(default_factory=utc_now_iso)
    actor: str
    role: str
    acting_role: str = ""
    event_type: str
    step_id: str | None = None
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    plan_version: int = 1
    state_diff: list[dict[str, Any]] = Field(default_factory=list)
    latency_ms: int | None = None
    prev_hash: str = ""
    event_hash: str = ""


class RunRecord(BaseModel):
    run_id: str
    created_at: str
    updated_at: str
    created_by: str
    status: RunStatus
    prompt: str
    starting_url: str | None = None
    requested_allowed_domains: list[str] = Field(default_factory=list)
    output_format: OutputFormat = OutputFormat.MARKDOWN
    plan: WorkflowPlan | None = None
    step_results: list[StepExecutionResult] = Field(default_factory=list)
    pending_approval: ApprovalRequest | None = None
    approvals: list[ApprovalRequest] = Field(default_factory=list)
    final_output: str | None = None
    final_structured: dict[str, Any] | None = None
    verification_summary: dict[str, Any] | None = None
    browser_session_id: str | None = None
    error: str | None = None
    archived: bool = False


class PlanRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=3000)
    starting_url: str | None = Field(default=None, max_length=2000)
    allowed_domains: str | list[str] | None = None
    output_format: OutputFormat = OutputFormat.MARKDOWN
    clarification_answers: str | None = Field(default=None, max_length=2000)
    preview_role: Role | None = None


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=500)


class ChatThread(BaseModel):
    thread_id: str
    title: str
    created_at: str
    updated_at: str
    created_by: str
    active_run_id: str | None = None


class ChatMessage(BaseModel):
    message_id: str
    thread_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    run_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=3000)
    starting_url: str | None = Field(default=None, max_length=2000)
    allowed_domains: str | list[str] | None = None
    output_format: OutputFormat = OutputFormat.MARKDOWN
    preview_role: Role | None = None
