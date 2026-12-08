"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "./api";
import type {
  AppConfig,
  AuthUser,
  ChatThread,
  DemoState,
  OutputFormat,
  Role,
  RunRecord,
  RuntimeSettingsResponse,
  StarterPreset,
  ThreadBundle,
  WorkflowPlan,
} from "./types";

export const qk = {
  config: ["config"] as const,
  me: ["auth", "me"] as const,
  threads: ["chat", "threads"] as const,
  thread: (id: string) => ["chat", "thread", id] as const,
  runs: ["runs"] as const,
  run: (id: string) => ["run", id] as const,
  starters: ["starters"] as const,
  actions: ["actions"] as const,
  demoState: ["demo", "state"] as const,
  settings: ["settings"] as const,
};

export function useConfigQuery() {
  return useQuery({
    queryKey: qk.config,
    queryFn: () => apiFetch<AppConfig>("/api/config"),
  });
}

export function useMeQuery() {
  return useQuery({
    queryKey: qk.me,
    queryFn: () => apiFetch<{ user: AuthUser | null; role: Role }>("/api/auth/me"),
  });
}

export function useThreadsQuery() {
  return useQuery({
    queryKey: qk.threads,
    queryFn: () => apiFetch<{ threads: ChatThread[] }>("/api/chat/threads"),
  });
}

export function useRunsQuery() {
  return useQuery({
    queryKey: qk.runs,
    queryFn: () => apiFetch<{ runs: RunRecord[] }>("/api/runs"),
  });
}

export function useThreadBundleQuery(threadId: string | null) {
  return useQuery({
    queryKey: threadId ? qk.thread(threadId) : ["chat", "thread", "none"],
    queryFn: () => apiFetch<ThreadBundle>(`/api/chat/threads/${threadId}`),
    enabled: Boolean(threadId),
    refetchInterval: (query) => {
      const status = query.state.data?.active_run?.status;
      return status === "running" || status === "awaiting_approval" ? 850 : false;
    },
  });
}

export function useRunDetailQuery(runId: string | null) {
  return useQuery({
    queryKey: runId ? qk.run(runId) : ["run", "none"],
    queryFn: () => apiFetch<{ run: RunRecord; audit_events: ThreadBundle["audit_events"] }>(`/api/runs/${runId}`),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.run?.status;
      return status === "running" || status === "awaiting_approval" ? 850 : false;
    },
  });
}

export function useStartersQuery() {
  return useQuery({
    queryKey: qk.starters,
    queryFn: () => apiFetch<{ starters: StarterPreset[] }>("/api/starters"),
  });
}

export function useDemoStateQuery() {
  return useQuery({
    queryKey: qk.demoState,
    queryFn: () => apiFetch<DemoState>("/api/demo/state"),
  });
}

export function useSettingsQuery(enabled: boolean) {
  return useQuery({
    queryKey: qk.settings,
    queryFn: () => apiFetch<RuntimeSettingsResponse>("/api/settings"),
    enabled,
  });
}

export function useSendChatMessageMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      threadId: string | null;
      message: string;
      starting_url?: string | null;
      allowed_domains?: string | null;
      output_format?: OutputFormat;
      preview_role?: Role | null;
    }): Promise<ThreadBundle> => {
      let tid = input.threadId;
      if (!tid) {
        const created = await apiFetch<{ thread: ChatThread }>("/api/chat/threads", {
          method: "POST",
          body: JSON.stringify({ title: "New Workflow Chat" }),
        });
        tid = created.thread.thread_id;
      }
      return apiFetch<ThreadBundle>(`/api/chat/threads/${tid}/messages`, {
        method: "POST",
        body: JSON.stringify({
          message: input.message,
          starting_url: input.starting_url || null,
          allowed_domains: input.allowed_domains || null,
          output_format: input.output_format || "markdown",
          preview_role: input.preview_role || null,
        }),
      });
    },
    onSuccess: (bundle) => {
      qc.setQueryData(qk.thread(bundle.thread.thread_id), bundle);
      qc.invalidateQueries({ queryKey: qk.threads });
      qc.invalidateQueries({ queryKey: qk.runs });
      qc.invalidateQueries({ queryKey: qk.starters });
    },
  });
}

export function useApproveAndRunMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (runId: string) => {
      await apiFetch(`/api/runs/${runId}/approve-plan`, { method: "POST" });
      return apiFetch<{ run: RunRecord; audit_events: ThreadBundle["audit_events"] }>(
        `/api/runs/${runId}/start`,
        { method: "POST" }
      );
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["chat"] });
      qc.invalidateQueries({ queryKey: qk.runs });
      qc.invalidateQueries({ queryKey: qk.demoState });
      qc.invalidateQueries({ queryKey: qk.starters });
    },
  });
}

export function useActionDecisionMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      runId: string;
      approvalId: string;
      decision: "approve" | "reject";
      reason?: string;
    }) => {
      return apiFetch<{ run: RunRecord; audit_events: ThreadBundle["audit_events"] }>(
        `/api/runs/${input.runId}/approvals/${input.approvalId}`,
        {
          method: "POST",
          body: JSON.stringify({
            decision: input.decision,
            reason: input.reason || (input.decision === "approve" ? "Approved in Spatial Studio" : "Rejected in Spatial Studio"),
          }),
        }
      );
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["chat"] });
      qc.invalidateQueries({ queryKey: qk.runs });
      qc.invalidateQueries({ queryKey: qk.demoState });
      qc.invalidateQueries({ queryKey: qk.starters });
    },
  });
}

export function useUpdatePlanMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { runId: string; plan: WorkflowPlan }) =>
      apiFetch<{ run: RunRecord; audit_events: ThreadBundle["audit_events"] }>(
        `/api/runs/${input.runId}/plan`,
        {
          method: "PUT",
          body: JSON.stringify(input.plan),
        }
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["chat"] });
      qc.invalidateQueries({ queryKey: qk.runs });
    },
  });
}

export function useDemoResetMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<{ ok: boolean }>("/api/demo/reset", { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: qk.demoState });
      qc.invalidateQueries({ queryKey: qk.starters });
    },
  });
}
