"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Copy,
  Download,
  FileText,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { qk, useDemoStateQuery } from "@/lib/queries";
import type { AuditEvent, RunRecord } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { SafeMarkdown } from "./markdown-renderer";

export function EvidenceGrid({ data }: { data: Record<string, unknown> }) {
  const entries = Object.entries(data || {});
  if (!entries.length) return null;
  return (
    <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
      {entries.map(([k, v]) => {
        const valStr = typeof v === "string" ? v : JSON.stringify(v);
        const wide = valStr.length > 48 || k.toLowerCase().includes("reason");
        return (
          <div
            key={k}
            className={cn(
              "rounded-lg border border-slate-900/8 bg-[#F9FAFB] px-2.5 py-2",
              wide && "sm:col-span-2"
            )}
          >
            <div className="font-mono text-[10px] font-semibold uppercase tracking-wide text-[#4E596E]">
              {k.replace(/_/g, " ")}
            </div>
            <div className="mt-0.5 break-words font-mono text-[11.5px] font-medium text-[#0B0F19]">
              {valStr}
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function ResultsPane({
  run,
  onEditWorkflow,
  onAskStep,
  onFollowUp,
  onToast,
}: {
  run: RunRecord | null;
  onEditWorkflow: () => void;
  onAskStep: (stepId: string) => void;
  onFollowUp: (prompt: string) => void;
  onToast: (msg: string) => void;
}) {
  const qc = useQueryClient();
  const [showRaw, setShowRaw] = useState(false);

  const retryMutation = useMutation({
    mutationFn: (stepId: string) =>
      apiFetch(`/api/runs/${run?.run_id}/steps/${stepId}/retry`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["chat"] });
      qc.invalidateQueries({ queryKey: qk.runs });
      qc.invalidateQueries({ queryKey: qk.demoState });
    },
  });

  const alternateMutation = useMutation({
    mutationFn: (stepId: string) =>
      apiFetch(`/api/runs/${run?.run_id}/steps/${stepId}/alternate`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["chat"] });
      qc.invalidateQueries({ queryKey: qk.runs });
      qc.invalidateQueries({ queryKey: qk.demoState });
    },
  });

  if (
    !run ||
    (run.status === "draft" &&
      !(run.step_results || []).some((s) => s.status !== "pending") &&
      !run.final_output &&
      !run.error)
  ) {
    return (
      <div className="flex flex-col items-center justify-center p-10 text-center text-xs text-[#4E596E]">
        <FileText className="mb-2 h-8 w-8 text-slate-400" />
        <p className="font-semibold text-[#0B0F19]">No Execution Results Yet</p>
        <p className="mt-1">Approve and run the proposed workflow to view step evidence and verified state diffs.</p>
      </div>
    );
  }

  const results = run.step_results || [];
  const total = results.length;
  const doneCount = results.filter((s) =>
    ["succeeded", "partially_succeeded", "failed", "cancelled", "skipped"].includes(s.status)
  ).length;
  const pct = total > 0 ? Math.round((doneCount / total) * 100) : 0;

  return (
    <div className="flex flex-col gap-3.5">
      {/* Progress Card */}
      <div className="rounded-xl border border-slate-900/10 bg-white p-3.5 shadow-xs">
        <div className="mb-2 flex items-center justify-between text-xs">
          <strong className="text-[#0B0F19]">Execution Progress</strong>
          <span className="font-mono text-[11px] text-[#4E596E] tabular-nums">
            {doneCount}/{total} steps
            {run.browser_session_id ? ` · Session ${run.browser_session_id}` : ""}
          </span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
          <div
            className={cn(
              "h-full rounded-full bg-[#2563EB] transition-all duration-300",
              run.status === "succeeded" && "bg-[#10B981]",
              run.status === "running" && "animate-pulse"
            )}
            style={{ width: `${pct}%` }}
          />
        </div>
        {run.error && (
          <div className="mt-2.5 rounded-lg border border-[#B91C1C]/30 bg-[#FEF2F2] px-3 py-2 text-xs text-[#7F1D1D]">
            {run.error}
          </div>
        )}
      </div>

      {/* Step Results */}
      {results.map((sr, stepIndex) => (
        <div
          key={sr.step_id}
          className="rounded-xl border border-slate-900/10 bg-white p-3.5 text-xs shadow-xs"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 font-bold text-[#0B0F19]">
              <span>{sr.step_title || sr.step_id}</span>
              {sr.retry_count > 0 && <Badge>Retried x{sr.retry_count}</Badge>}
              {sr.recovered_from_step_id && (
                <Badge variant="amber">Auto-Recovered</Badge>
              )}
            </div>
            <Badge
              variant={
                sr.status === "succeeded"
                  ? "emerald"
                  : sr.status === "failed"
                    ? "destructive"
                    : sr.status === "running"
                      ? "cobalt"
                      : "default"
              }
            >
              {sr.status.replace(/_/g, " ")}
            </Badge>
          </div>

          {sr.summary && (
            <p className="mt-2 rounded-lg border border-slate-900/8 bg-[#F9FAFB] px-3 py-2 text-[#273043]">
              {sr.summary}
            </p>
          )}

          {sr.state_diff?.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-1.5 rounded-lg border border-[#10B981]/35 bg-[#ECFDF5] px-2.5 py-2 text-[11px] text-[#065F46]">
              <strong>Verified DB State Diff:</strong>
              {sr.state_diff.map((d, i) => {
                const f = d.fields || {};
                const firstKey = f.status ? "status" : f._row ? "_row" : Object.keys(f)[0];
                const pair = firstKey ? f[firstKey] : {};
                return (
                  <span
                    key={i}
                    className="rounded border border-[#10B981]/40 bg-white px-1.5 py-0.5 font-mono"
                  >
                    {d.table} {d.row_id}: {String(pair.before ?? "none")} -&gt;{" "}
                    <strong>{String(pair.after ?? "updated")}</strong>
                  </span>
                );
              })}
            </div>
          )}

          <EvidenceGrid data={sr.extracted_data} />

          {sr.source_urls?.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px]">
              <strong className="text-[#4E596E]">Sources:</strong>
              {sr.source_urls.map((u) => (
                <code
                  key={u}
                  className="rounded border border-slate-900/10 bg-[#F9FAFB] px-1.5 py-0.5 font-mono text-[10.5px]"
                >
                  {u}
                </code>
              ))}
            </div>
          )}

          {sr.error && (
            <div className="mt-2 rounded-lg border border-[#B91C1C]/30 bg-[#FEF2F2] px-2.5 py-1.5 text-[#7F1D1D]">
              {sr.error}
            </div>
          )}

          {sr.status === "failed" && (
            <div className="mt-3 rounded-lg border border-[#F59E0B]/40 bg-[#FFFBEB] p-3">
              <div className="font-semibold text-[#92400E]">
                Step {stepIndex + 1} failed: {sr.error || sr.summary || "Execution was not completed"}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                <Button
                  size="sm"
                  disabled={retryMutation.isPending}
                  onClick={() => retryMutation.mutate(sr.step_id)}
                >
                  <RotateCcw className="h-3 w-3" />
                  Retry
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={alternateMutation.isPending}
                  onClick={() => alternateMutation.mutate(sr.step_id)}
                >
                  <Sparkles className="h-3 w-3" />
                  Use alternative path
                </Button>
                <Button size="sm" variant="secondary" onClick={onEditWorkflow}>
                  Edit step
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => onAskStep(sr.step_id)}
                >
                  Ask me
                </Button>
              </div>
            </div>
          )}
        </div>
      ))}

      {/* Final Verified Answer */}
      {run.final_output && (
        <div className="rounded-xl border border-slate-900/12 bg-white p-4 shadow-xs text-xs">
          <div className="mb-2 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-[#10B981]" />
              <strong className="font-[family-name:var(--font-display)] text-sm text-[#0B0F19]">
                Verified Answer
              </strong>
              <Badge variant={run.verification_summary?.overall_passed ? "emerald" : "amber"}>
                {run.verification_summary?.steps_succeeded ?? 0}/
                {run.verification_summary?.steps_total ?? 0} verified
              </Badge>
            </div>
            <div className="flex gap-1.5">
              <Button size="sm" variant="secondary" onClick={() => setShowRaw((v) => !v)}>
                {showRaw ? "Formatted" : "Raw"}
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  navigator.clipboard.writeText(run.final_output || "");
                  onToast("Copied verified answer to clipboard");
                }}
              >
                <Copy className="h-3 w-3" />
                Copy
              </Button>
            </div>
          </div>

          {showRaw ? (
            <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-lg border border-slate-900/8 bg-[#F9FAFB] p-3 font-mono text-[11.5px] text-[#0B0F19]">
              {run.final_output}
            </pre>
          ) : (
            <div className="max-h-96 overflow-auto rounded-lg border border-slate-900/8 bg-[#F9FAFB] p-3.5">
              <SafeMarkdown content={run.final_output} />
            </div>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            {run.prompt.toLowerCase().includes("payment") && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => onFollowUp("Refund this payment")}
              >
                Refund this payment
              </Button>
            )}
            {(run.prompt.toLowerCase().includes("report") ||
              run.prompt.toLowerCase().includes("month")) && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => onFollowUp("Export this report")}
              >
                Export this report
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export function AppStatePane({ run }: { run: RunRecord | null }) {
  const qc = useQueryClient();
  const { data: state, isLoading } = useDemoStateQuery();

  const changedIds = new Set<string>();
  (run?.step_results || []).forEach((sr) => {
    (sr.state_diff || []).forEach((d) => {
      if (d.row_id) changedIds.add(String(d.row_id));
    });
  });

  if (isLoading || !state) {
    return (
      <div className="flex items-center gap-2 p-6 text-xs text-[#4E596E]">
        <RefreshCw className="h-4 w-4 animate-spin" />
        Loading workspace tables...
      </div>
    );
  }

  const tables: Array<[string, Array<Record<string, unknown>>, string[]]> = [
    ["Payments", state.payments, ["payment_id", "customer", "amount_usd", "status", "error_code"]],
    ["Refunds", state.refunds, ["refund_id", "payment_id", "amount_usd", "idempotency_key"]],
    ["Customers", state.customers, ["customer_id", "name", "tier", "risk_flag"]],
    ["Products", state.products, ["product_id", "name", "category", "price_usd", "rating"]],
    ["Orders", state.orders, ["order_id", "customer_id", "product_id", "total_usd", "status"]],
    ["Invoices", state.invoices, ["invoice_id", "order_id", "amount_usd", "status"]],
    ["Reports", state.reports, ["report_id", "billing_month", "title", "created_at"]],
  ];

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-[#273043]">
          Live Workspace SQLite Tables
        </span>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => qc.invalidateQueries({ queryKey: qk.demoState })}
        >
          <RefreshCw className="h-3 w-3" />
          Refresh
        </Button>
      </div>

      {tables.map(([label, rows, cols]) => (
        <div key={label} className="overflow-hidden rounded-xl border border-slate-900/10 bg-white shadow-xs">
          <div className="flex items-center justify-between border-b border-slate-900/8 bg-[#F9FAFB] px-3 py-2">
            <span className="text-xs font-bold text-[#0B0F19]">{label}</span>
            <Badge>{rows.length}</Badge>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[11px]">
              <thead>
                <tr className="border-b border-slate-900/8">
                  {cols.map((c) => (
                    <th key={c} className="px-2.5 py-1.5 font-mono font-semibold text-[#4E596E]">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, idx) => {
                  const isChanged = changedIds.has(String(r[cols[0]] ?? ""));
                  return (
                    <tr
                      key={idx}
                      className={cn(
                        "border-b border-slate-900/5 last:border-0",
                        isChanged && "bg-[#ECFDF5]"
                      )}
                    >
                      {cols.map((c) => (
                        <td key={c} className="px-2.5 py-1.5 font-mono text-[#0B0F19]">
                          {String(r[c] ?? "")}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  );
}

export function AuditTrailPane({
  runId,
  events,
}: {
  runId: string | null;
  events: AuditEvent[];
}) {
  const [filter, setFilter] = useState<"all" | "steps" | "approvals">("all");
  const [verifyMsg, setVerifyMsg] = useState<{ valid: boolean; reason: string } | null>(null);

  const verifyMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ valid: boolean; reason: string }>(
        `/api/audit/verify${runId ? `?run_id=${encodeURIComponent(runId)}` : ""}`
      ),
    onSuccess: (res) => setVerifyMsg(res),
  });

  const filtered = (events || []).filter((ev) => {
    if (filter === "steps") return ev.event_type.startsWith("step_") || ev.event_type.startsWith("run_");
    if (filter === "approvals")
      return ev.event_type.includes("approval") || ev.event_type.includes("plan_") || ev.event_type.includes("policy");
    return true;
  });

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-900/10 bg-white p-3">
        <div className="flex items-center gap-2">
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value as "all" | "steps" | "approvals")}
            className="h-8 rounded-lg border border-slate-900/15 bg-white px-2 text-xs"
          >
            <option value="all">All events</option>
            <option value="steps">Step execution</option>
            <option value="approvals">Approvals &amp; policy</option>
          </select>
          <Button
            size="sm"
            variant="secondary"
            disabled={verifyMutation.isPending}
            onClick={() => verifyMutation.mutate()}
          >
            <ShieldCheck className="h-3.5 w-3.5 text-[#047857]" />
            Verify Chain
          </Button>
        </div>

        {runId && (
          <div className="flex gap-1.5">
            <a
              href={`/api/runs/${encodeURIComponent(runId)}/audit/export?format=json`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-8 items-center gap-1 rounded-md border border-slate-900/15 bg-white px-2.5 text-[11px] font-semibold text-[#0B0F19] hover:bg-[#F9FAFB]"
            >
              <Download className="h-3 w-3" />
              JSON
            </a>
            <a
              href={`/api/runs/${encodeURIComponent(runId)}/audit/export?format=csv`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-8 items-center gap-1 rounded-md border border-slate-900/15 bg-white px-2.5 text-[11px] font-semibold text-[#0B0F19] hover:bg-[#F9FAFB]"
            >
              <Download className="h-3 w-3" />
              CSV
            </a>
          </div>
        )}
      </div>

      {verifyMsg && (
        <div
          className={cn(
            "rounded-lg border px-3 py-2 text-xs font-medium",
            verifyMsg.valid
              ? "border-[#10B981]/40 bg-[#ECFDF5] text-[#065F46]"
              : "border-[#B91C1C]/35 bg-[#FEF2F2] text-[#7F1D1D]"
          )}
        >
          {verifyMsg.reason}
        </div>
      )}

      {filtered.length === 0 ? (
        <p className="py-8 text-center text-xs text-[#4E596E]">No matching audit events.</p>
      ) : (
        filtered.map((ev, idx) => (
          <div
            key={`${ev.timestamp}-${idx}`}
            className={cn(
              "rounded-xl border border-slate-900/10 bg-white p-3 text-xs shadow-xs",
              idx === filtered.length - 1 && "border-[#10B981]/45",
              ev.event_type.includes("approval") && "border-l-2 border-l-[#F59E0B]",
              (ev.event_type.includes("cancel") || ev.event_type.includes("block")) &&
                "border-l-2 border-l-[#B91C1C]"
            )}
          >
            <div className="flex items-center justify-between gap-2">
              <strong className="font-mono text-[#0B0F19]">{ev.event_type}</strong>
              <span className="font-mono text-[11px] text-[#4E596E]">
                {ev.actor} ({ev.role})
              </span>
            </div>
            <p className="mt-1 text-[#273043]">{ev.message}</p>
            <div className="mt-1.5 font-mono text-[10.5px] text-[#4E596E] tabular-nums">
              {ev.timestamp}
              {ev.step_id ? ` · step: ${ev.step_id}` : ""}
              {ev.latency_ms != null ? ` · ${ev.latency_ms} ms` : ""}
              {ev.event_hash ? ` · sha256:${ev.event_hash.slice(0, 12)}` : ""}
            </div>
          </div>
        ))
      )}
    </div>
  );
}
