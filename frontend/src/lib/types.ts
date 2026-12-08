export type Role = "owner" | "operator" | "viewer";

export type RunStatus =
  | "draft"
  | "awaiting_approval"
  | "running"
  | "succeeded"
  | "partially_succeeded"
  | "failed"
  | "cancelled";

export type StepStatus =
  | "pending"
  | "awaiting_approval"
  | "running"
  | "succeeded"
  | "partially_succeeded"
  | "failed"
  | "skipped"
  | "cancelled";

export type StepActionCategory =
  | "navigate"
  | "read_only"
  | "extract"
  | "form_input"
  | "consequential"
  | "app_action";

export type OutputFormat = "markdown" | "table_and_summary" | "json" | "text";

export interface WorkflowStep {
  id: string;
  title: string;
  purpose: string;
  browser_goal: string;
  target_url?: string | null;
  action_category: StepActionCategory;
  action_name?: string | null;
  action_params?: Record<string, unknown>;
  expected_result: string;
  required_fields: string[];
  requires_approval: boolean;
  approval_reason?: string | null;
  permission: "allowed" | "needs_approval" | "blocked";
  permission_reason?: string | null;
}

export interface VerificationRule {
  require_source_urls: boolean;
  expected_entities: string[];
  required_evidence_keys: string[];
  allow_partial_results: boolean;
  completion_criteria: string;
}

export interface SiteSuggestion {
  domain: string;
  label: string;
  reason: string;
  starting_url?: string | null;
}

export interface IntentFrame {
  goal_type: string;
  entities: Record<string, unknown>;
  confidence: number;
  missing_slots: string[];
}

export interface ClarificationOption {
  label: string;
  value: string;
  description: string;
}

export interface ClarificationRequest {
  kind: "site" | "parameter" | "entity" | "ambiguity";
  question: string;
  options: ClarificationOption[];
}

export interface PathAlternative {
  actions: string[];
  total_cost: number;
  reason: string;
}

export interface PathExplanation {
  chosen_path: string[];
  total_cost: number;
  alternatives: PathAlternative[];
  skipped_steps: Array<{ action: string; reason: string }>;
  step_reasons: Array<{ action: string; reason: string }>;
}

export interface WorkflowPlan {
  workflow_name: string;
  original_goal: string;
  starting_url?: string | null;
  allowed_domains: string[];
  output_format: OutputFormat;
  planning_strategy: "browser_workflow" | "shortest_action_graph" | "hybrid";
  allow_auto_recovery: boolean;
  steps: WorkflowStep[];
  verification: VerificationRule;
  needs_clarification: boolean;
  clarifying_questions: string[];
  suggested_sites: SiteSuggestion[];
  intent_frame?: IntentFrame | null;
  clarification?: ClarificationRequest | null;
  explanation?: PathExplanation | null;
  safety_notes: string[];
}

export interface StateDiffEntry {
  table: string;
  row_id: string;
  fields: Record<string, { before?: unknown; after?: unknown }>;
}

export interface StepExecutionResult {
  step_id: string;
  step_title: string;
  status: StepStatus;
  started_at?: string | null;
  ended_at?: string | null;
  summary: string;
  extracted_data: Record<string, unknown>;
  source_urls: string[];
  domains_visited: string[];
  missing_fields: string[];
  uncertainties: string[];
  trace_notes: string[];
  browser_session_id?: string | null;
  agent_steps_taken: number;
  verification_passed: boolean;
  verification_notes: string[];
  recovered_from_step_id?: string | null;
  retry_count: number;
  recovery_strategy?: string | null;
  failure_actions: string[];
  state_diff: StateDiffEntry[];
  error?: string | null;
}

export interface ApprovalRequest {
  approval_id: string;
  run_id: string;
  step_id: string;
  kind: "consequential_action" | "domain_addition";
  proposed_action: string;
  target_site: string;
  action_fingerprint: string;
  proposed_domains: string[];
  risk_level: "read" | "low_write" | "consequential";
  target_record?: string | null;
  before_after_preview: Record<string, unknown>;
  amount_usd?: number | null;
  reversible: boolean;
  acting_role?: string | null;
  status: "pending" | "approved" | "rejected";
  decided_by?: string | null;
  decided_at?: string | null;
  reason?: string | null;
}

export interface AuditEvent {
  id?: number | null;
  run_id: string;
  timestamp: string;
  actor: string;
  role: string;
  acting_role: string;
  event_type: string;
  step_id?: string | null;
  message: string;
  details: Record<string, unknown>;
  plan_version: number;
  state_diff: StateDiffEntry[];
  latency_ms?: number | null;
  prev_hash: string;
  event_hash: string;
}

export interface RunRecord {
  run_id: string;
  created_at: string;
  updated_at: string;
  created_by: string;
  status: RunStatus;
  prompt: string;
  starting_url?: string | null;
  requested_allowed_domains: string[];
  output_format: OutputFormat;
  plan?: WorkflowPlan | null;
  step_results: StepExecutionResult[];
  pending_approval?: ApprovalRequest | null;
  approvals: ApprovalRequest[];
  final_output?: string | null;
  final_structured?: Record<string, unknown> | null;
  verification_summary?: {
    overall_passed?: boolean;
    steps_succeeded?: number;
    steps_total?: number;
  } | null;
  browser_session_id?: string | null;
  error?: string | null;
  archived?: boolean;
}

export interface ChatThread {
  thread_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  created_by: string;
  active_run_id?: string | null;
}

export interface ChatMessage {
  message_id: string;
  thread_id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  run_id?: string | null;
  metadata: Record<string, unknown>;
}

export interface ThreadBundle {
  thread: ChatThread;
  messages: ChatMessage[];
  active_run: RunRecord | null;
  audit_events: AuditEvent[];
}

export interface AuthUser {
  user_id?: string;
  full_name: string;
  email: string;
  role: Role;
}

export interface AppConfig {
  auth_mode: string;
  actor: string;
  role: Role;
  user?: AuthUser | null;
  browser_mode: string;
  provider: string;
  model: string;
  has_model_credentials: boolean;
  llm_provider?: string;
  llm_model?: string;
  model_ready?: boolean;
  model_detail?: string;
  output_formats?: OutputFormat[];
  enable_browser_connector: boolean;
}

export interface StarterPreset {
  id: string;
  title: string;
  subtitle: string;
  prompt: string;
  starting_url?: string;
  allowed_domains?: string;
  output_format?: OutputFormat;
  preview_role?: Role | null;
  browser_only?: boolean;
}

export interface DemoState {
  payments: Array<Record<string, unknown>>;
  refunds: Array<Record<string, unknown>>;
  customers: Array<Record<string, unknown>>;
  products: Array<Record<string, unknown>>;
  orders: Array<Record<string, unknown>>;
  invoices: Array<Record<string, unknown>>;
  reports: Array<Record<string, unknown>>;
  faults?: {
    fault_type?: string | null;
    remaining?: number;
  };
}

export interface RuntimeSettingsResponse {
  resolved_provider?: string;
  resolved_model?: string;
  has_model_credentials?: boolean;
  keys?: Record<string, { configured: boolean; masked: string }>;
  values: {
    llm_provider: string;
    llm_model: string;
    openai_base_url: string;
    browser_mode: string;
    planner_mode: string;
    browser_executable_path: string;
    max_workflow_steps: number;
    max_browser_steps_per_step: number;
    step_timeout_seconds: number;
    run_timeout_seconds: number;
    browser_headless: boolean;
    auto_approve_low_write: boolean;
    enable_browser_connector: boolean;
    allow_localhost_targets: boolean;
    anonymized_telemetry: boolean;
  };
}
