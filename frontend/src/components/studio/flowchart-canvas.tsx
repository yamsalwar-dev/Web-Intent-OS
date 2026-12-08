"use client";

import { useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { AlertTriangle, CheckCircle2, ChevronDown, Code2, GitBranch, Pencil } from "lucide-react";
import type { RunRecord, StepExecutionResult, WorkflowPlan, WorkflowStep } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { cn } from "@/lib/utils";

function PermissionPill({ step }: { step: WorkflowStep }) {
  if (step.permission === "blocked") {
    return (
      <Badge variant="destructive" title={step.permission_reason || ""}>
        {step.permission_reason?.toLowerCase().includes("owner")
          ? "Requires Owner"
          : "Permission Denied"}
      </Badge>
    );
  }
  if (step.permission === "needs_approval" || step.requires_approval) {
    return (
      <Badge variant="amber" title={step.permission_reason || ""}>
        Needs Approval
      </Badge>
    );
  }
  return (
    <Badge variant="emerald" title={step.permission_reason || ""}>
      Allowed
    </Badge>
  );
}

function StatusBadge({ status }: { status: string }) {
  const clean = status.replace(/_/g, " ");
  if (status === "succeeded") return <Badge variant="emerald">{clean}</Badge>;
  if (status === "failed" || status === "cancelled") return <Badge variant="destructive">{clean}</Badge>;
  if (status === "awaiting_approval") return <Badge variant="amber">{clean}</Badge>;
  if (status === "running") return <Badge variant="cobalt">{clean}</Badge>;
  return <Badge>{clean}</Badge>;
}

export function FlowchartCanvas({
  run,
  onSavePlan,
  isSavingPlan,
}: {
  run: RunRecord;
  onSavePlan: (plan: WorkflowPlan) => Promise<void>;
  isSavingPlan: boolean;
}) {
  const plan = run.plan;
  const reduceMotion = useReducedMotion();
  const [selectedStepId, setSelectedStepId] = useState<string | null>(
    plan?.steps?.[0]?.id ?? null
  );
  const [editMode, setEditMode] = useState<boolean>(false);
  const [jsonText, setJsonText] = useState<string>("");
  const [editError, setEditError] = useState<string | null>(null);
  const [showWhy, setShowWhy] = useState(false);

  if (!plan) return null;

  const steps = plan.steps || [];
  const stepResultMap = new Map<string, StepExecutionResult>();
  (run.step_results || []).forEach((sr) => stepResultMap.set(sr.step_id, sr));

  const activeSelectedId =
    selectedStepId && steps.some((s) => s.id === selectedStepId)
      ? selectedStepId
      : steps[0]?.id ?? null;
  const selectedIdx = steps.findIndex((s) => s.id === activeSelectedId);
  const selectedStep = selectedIdx >= 0 ? steps[selectedIdx] : null;
  const selectedSr = selectedStep ? stepResultMap.get(selectedStep.id) : undefined;

  const isActive = run.status === "running" || run.status === "awaiting_approval";
  const isTerminal = ["succeeded", "partially_succeeded", "failed", "cancelled"].includes(
    run.status
  );

  const openEditor = () => {
    setJsonText(JSON.stringify(plan, null, 2));
    setEditError(null);
    setEditMode(true);
  };

  const handleSave = async () => {
    try {
      const parsed = JSON.parse(jsonText) as WorkflowPlan;
      setEditError(null);
      await onSavePlan(parsed);
      setEditMode(false);
    } catch (err) {
      setEditError(err instanceof Error ? err.message : "Invalid JSON plan");
    }
  };

  if (editMode) {
    return (
      <div className="flex flex-col gap-3 rounded-xl border border-slate-900/12 bg-white p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-semibold text-[#0B0F19]">
            <Code2 className="h-4 w-4 text-[#2563EB]" />
            Edit WorkflowPlan JSON
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" onClick={() => setEditMode(false)}>
              Cancel
            </Button>
            <Button size="sm" onClick={handleSave} disabled={isSavingPlan}>
              {isSavingPlan ? "Saving..." : "Save Plan"}
            </Button>
          </div>
        </div>
        {editError && (
          <div className="rounded-lg border border-[#B91C1C]/30 bg-[#FEF2F2] px-3 py-2 text-xs text-[#7F1D1D]">
            {editError}
          </div>
        )}
        <Textarea
          rows={18}
          value={jsonText}
          onChange={(e) => setJsonText(e.target.value)}
          className="font-mono text-[11.5px]"
        />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3.5">
      {/* Plan Header */}
      <div className="rounded-xl border border-slate-900/10 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="font-[family-name:var(--font-display)] text-base font-bold text-[#0B0F19]">
              {plan.workflow_name}
            </h3>
            <p className="mt-0.5 font-mono text-[11px] text-[#4E596E]">
              Run {run.run_id} · Strategy: {plan.planning_strategy.replace(/_/g, " ")} ·{" "}
              {plan.allowed_domains.length
                ? `Domains: ${plan.allowed_domains.join(", ")}`
                : "Target: Internal App Actions"}
            </p>
          </div>
          <Button
            size="sm"
            variant="secondary"
            disabled={isActive || isTerminal}
            onClick={openEditor}
          >
            <Pencil className="h-3.5 w-3.5" />
            Edit JSON
          </Button>
        </div>

        {plan.safety_notes?.length > 0 && (
          <div className="mt-2.5 rounded-lg border border-slate-900/8 bg-[#F9FAFB] px-3 py-2 text-xs text-[#273043]">
            <strong>Policy:</strong> {plan.safety_notes.join(" ")}
          </div>
        )}
      </div>

      {/* Interactive SVG Flowchart */}
      <div className="flex flex-col items-center rounded-xl border border-slate-900/10 bg-white p-4 shadow-xs">
        {/* Intent Trigger */}
        <div className="w-full max-w-[440px] rounded-xl border border-[#2563EB]/30 bg-[#EFF6FF] p-3">
          <div className="mb-1 flex items-center justify-between text-[11px]">
            <span className="font-mono font-bold uppercase tracking-wider text-[#2563EB]">
              Intent Trigger
            </span>
            <span className="font-mono text-[#4E596E]">
              {plan.planning_strategy.replace(/_/g, " ")}
            </span>
          </div>
          <div className="text-xs font-bold text-[#0B0F19]">{plan.workflow_name}</div>
          <div className="mt-0.5 font-mono text-[11px] text-[#4E596E]">
            Scope:{" "}
            {plan.allowed_domains.length
              ? plan.allowed_domains.join(", ")
              : "Internal App Action Graph"}
          </div>
        </div>

        {/* Steps Cascade */}
        {steps.map((step, idx) => {
          const sr = stepResultMap.get(step.id);
          const status = sr ? sr.status : "pending";
          const isSelected = step.id === activeSelectedId;
          const catLabel = step.action_name
            ? `action: ${step.action_name}`
            : step.action_category;

          return (
            <div key={step.id} className="flex w-full flex-col items-center">
              {/* Bezier Edge Connector */}
              <div className="relative flex flex-col items-center py-0.5">
                <svg className="h-9 w-10" viewBox="0 0 40 36" aria-hidden="true">
                  <motion.path
                    d="M 20 0 C 20 12, 20 18, 20 28"
                    fill="none"
                    stroke={
                      status === "succeeded"
                        ? "#10B981"
                        : status === "running"
                          ? "#2563EB"
                          : "rgba(15,23,42,0.22)"
                    }
                    strokeWidth="2.2"
                    initial={{ pathLength: 0 }}
                    animate={{ pathLength: 1 }}
                    transition={{ duration: 0.25, delay: idx * 0.05 }}
                  />
                  <polygon
                    points="15,24 25,24 20,34"
                    fill={status === "succeeded" ? "#10B981" : "#2563EB"}
                  />
                </svg>
                {step.requires_approval && (
                  <span className="mb-1 inline-flex items-center gap-1 rounded-full border border-[#F59E0B]/50 bg-[#FFFBEB] px-2 py-0.5 font-mono text-[10px] font-bold text-[#92400E]">
                    <AlertTriangle className="h-2.5 w-2.5" />
                    Approval Gate
                  </span>
                )}
              </div>

              {/* Selectable Step Node */}
              <motion.button
                type="button"
                initial={{ opacity: 0.1, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: idx * 0.045, type: "spring", stiffness: 300, damping: 25 }}
                onClick={() => setSelectedStepId(step.id)}
                className={cn(
                  "w-full max-w-[440px] cursor-pointer rounded-xl border p-3 text-left transition-all",
                  isSelected
                    ? "border-[#2563EB] ring-2 ring-[#2563EB]/20"
                    : "border-slate-900/15 hover:border-[#2563EB]/50",
                  status === "succeeded" && "border-[#10B981]/50 bg-[#ECFDF5]/60",
                  status === "running" && "border-[#2563EB] bg-[#EFF6FF]",
                  status === "failed" && "border-[#B91C1C]/50 bg-[#FEF2F2]",
                  status === "pending" && "bg-white"
                )}
              >
                <div className="mb-1 flex flex-wrap items-center justify-between gap-1.5">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[11px] font-bold text-[#2563EB] tabular-nums">
                      Step {idx + 1}
                    </span>
                    <span className="font-mono text-[11px] text-[#4E596E]">{catLabel}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <PermissionPill step={step} />
                    {status !== "pending" && <StatusBadge status={status} />}
                  </div>
                </div>
                <div className="text-xs font-bold text-[#0B0F19]">{step.title}</div>
                <div className="mt-0.5 text-[11.5px] text-[#4E596E]">
                  {step.permission === "blocked" && step.permission_reason
                    ? step.permission_reason
                    : step.purpose}
                </div>
              </motion.button>
            </div>
          );
        })}

        {/* Final Verification Node */}
        <svg className="h-9 w-10" viewBox="0 0 40 36" aria-hidden="true">
          <path
            d="M 20 0 C 20 12, 20 18, 20 28"
            fill="none"
            stroke={run.status === "succeeded" ? "#10B981" : "rgba(15,23,42,0.22)"}
            strokeWidth="2.2"
          />
          <polygon
            points="15,24 25,24 20,34"
            fill={run.status === "succeeded" ? "#10B981" : "#64748B"}
          />
        </svg>

        <div
          className={cn(
            "w-full max-w-[440px] rounded-xl border p-3",
            run.status === "succeeded"
              ? "border-[#10B981]/50 bg-[#ECFDF5]"
              : run.status === "failed"
                ? "border-[#B91C1C]/40 bg-[#FEF2F2]"
                : "border-slate-900/15 bg-[#F9FAFB]"
          )}
        >
          <div className="mb-1 flex items-center justify-between">
            <span className="font-mono text-[11px] font-bold uppercase tracking-wider text-[#273043]">
              Verification Gate
            </span>
            <StatusBadge status={run.status} />
          </div>
          {run.status === "succeeded" ? (
            <motion.div
              key={`${run.run_id}-sealed`}
              initial={reduceMotion ? false : { opacity: 0, y: 4, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ type: "spring", stiffness: 300, damping: 25 }}
              className="flex items-center gap-2 text-xs font-bold text-[#065F46]"
            >
              <motion.span
                initial={reduceMotion ? false : { scale: 0.72, rotate: -12 }}
                animate={{ scale: 1, rotate: 0 }}
                transition={{ type: "spring", stiffness: 300, damping: 18, delay: 0.08 }}
                className="inline-flex"
              >
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              </motion.span>
              Evidence sealed
            </motion.div>
          ) : (
            <div className="text-xs font-bold text-[#0B0F19]">
              Verified Output &amp; Audit Ledger
            </div>
          )}
          <div className="mt-0.5 text-[11.5px] text-[#4E596E]">
            {plan.verification.completion_criteria}
          </div>
        </div>
      </div>

      {/* Selected Node Detail Inspector */}
      {selectedStep && (
        <div className="rounded-xl border border-slate-900/10 bg-white p-3.5 text-xs shadow-xs">
          <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
            <strong className="text-[#0B0F19]">
              Selected Node · Step {selectedIdx + 1}: {selectedStep.title}
            </strong>
            <div className="flex gap-1.5">
              <PermissionPill step={selectedStep} />
              {selectedSr && <StatusBadge status={selectedSr.status} />}
            </div>
          </div>
          {selectedStep.permission_reason && (
            <p className="mt-1 text-[#273043]">
              <strong>Permission:</strong> {selectedStep.permission_reason}
            </p>
          )}
          <p className="mt-1 text-[#273043]">
            <strong>Purpose:</strong> {selectedStep.purpose}
          </p>
          <p className="mt-1 text-[#273043]">
            <strong>Goal:</strong> {selectedStep.browser_goal}
          </p>
          <p className="mt-1 text-[#273043]">
            <strong>Expected:</strong> {selectedStep.expected_result}
          </p>
        </div>
      )}

      {/* Why This Path? (Dijkstra Cost Explanation) */}
      {plan.explanation && (plan.explanation.chosen_path?.length ?? 0) > 0 && (
        <div className="rounded-xl border border-slate-900/10 bg-white p-3.5 text-xs">
          <button
            type="button"
            onClick={() => setShowWhy((v) => !v)}
            className="flex w-full items-center justify-between font-semibold text-[#0B0F19] cursor-pointer"
          >
            <span className="flex items-center gap-2">
              <GitBranch className="h-3.5 w-3.5 text-[#2563EB]" />
              Why this path?
              <Badge variant="cobalt">Cost: {plan.explanation.total_cost}</Badge>
            </span>
            <ChevronDown className={cn("h-4 w-4 transition-transform", showWhy && "rotate-180")} />
          </button>
          {showWhy && (
            <div className="mt-3 flex flex-col gap-2 border-t border-slate-900/8 pt-2.5">
              <div className="flex flex-wrap items-center gap-1.5">
                <strong>Optimal path:</strong>
                {plan.explanation.chosen_path.map((act, i) => (
                  <span key={`${act}-${i}`} className="inline-flex items-center gap-1.5">
                    {i > 0 && <span className="text-[#4E596E]">-&gt;</span>}
                    <code className="rounded border border-[#2563EB]/25 bg-[#EFF6FF] px-1.5 py-0.5 font-mono text-[11px] text-[#1D4ED8]">
                      {act}
                    </code>
                  </span>
                ))}
              </div>
              {plan.explanation.step_reasons?.length > 0 && (
                <ul className="list-disc space-y-1 pl-4 text-[#273043]">
                  {plan.explanation.step_reasons.map((r, i) => (
                    <li key={i}>
                      <code>{r.action}</code> — {r.reason}
                    </li>
                  ))}
                </ul>
              )}
              {plan.explanation.skipped_steps?.length > 0 && (
                <div>
                  <strong>Skipped (already satisfied):</strong>
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-[#4E596E]">
                    {plan.explanation.skipped_steps.map((s, i) => (
                      <li key={i}>
                        <code>{s.action}</code> — {s.reason}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
