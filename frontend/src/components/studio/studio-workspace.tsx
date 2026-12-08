"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  Activity,
  ChevronDown,
  Command,
  CornerDownRight,
  Database,
  Info,
  LogOut,
  MessageSquarePlus,
  Play,
  RefreshCw,
  Send,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  Square,
  User,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import {
  qk,
  useActionDecisionMutation,
  useApproveAndRunMutation,
  useConfigQuery,
  useDemoResetMutation,
  useMeQuery,
  useRunDetailQuery,
  useRunsQuery,
  useSendChatMessageMutation,
  useStartersQuery,
  useThreadBundleQuery,
  useThreadsQuery,
  useUpdatePlanMutation,
} from "@/lib/queries";
import type {
  AppConfig,
  AuthUser,
  OutputFormat,
  Role,
  RunRecord,
  StarterPreset,
  WorkflowPlan,
} from "@/lib/types";
import { SiteHeader } from "@/components/brand-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { Dialog, DialogContent, Popover, PopoverContent, PopoverTrigger } from "@/components/ui/primitives";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { FlowchartCanvas } from "./flowchart-canvas";
import { HoldApproveButton } from "./hold-approve-button";
import { AppStatePane, AuditTrailPane, ResultsPane } from "./inspector-results-audit";
import { SafeMarkdown } from "./markdown-renderer";
import { SettingsDialog } from "./settings-dialog";
import { cn } from "@/lib/utils";

const TAB_LIST = [
  { id: "workflow", label: "Workflow" },
  { id: "results", label: "Results" },
  { id: "appstate", label: "App State" },
  { id: "audit", label: "Audit Trail" },
] as const;

export function StudioWorkspace({
  initialConfig,
  initialUser,
}: {
  initialConfig: AppConfig | null;
  initialUser: AuthUser | null;
}) {
  const router = useRouter();
  const qc = useQueryClient();

  const { data: configData } = useConfigQuery();
  const { data: meData } = useMeQuery();
  const config = configData ?? initialConfig;
  const user = meData?.user ?? initialUser;
  const role: Role = user?.role ?? config?.role ?? "owner";
  const isOwner = role === "owner";

  const { data: threadsData } = useThreadsQuery();
  const { data: runsData } = useRunsQuery();
  const { data: startersData } = useStartersQuery();

  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

  const threadBundleQuery = useThreadBundleQuery(selectedThreadId);
  const runDetailQuery = useRunDetailQuery(!selectedThreadId ? selectedRunId : null);

  const activeRun: RunRecord | null = selectedThreadId
    ? threadBundleQuery.data?.active_run ?? null
    : runDetailQuery.data?.run ?? null;
  const auditEvents = selectedThreadId
    ? threadBundleQuery.data?.audit_events ?? []
    : runDetailQuery.data?.audit_events ?? [];
  const messages = selectedThreadId ? threadBundleQuery.data?.messages ?? [] : [];

  const sendMessageMutation = useSendChatMessageMutation();
  const approveAndRunMutation = useApproveAndRunMutation();
  const actionDecisionMutation = useActionDecisionMutation();
  const updatePlanMutation = useUpdatePlanMutation();
  const demoResetMutation = useDemoResetMutation();

  const rejectPlanMutation = useMutation({
    mutationFn: (runId: string) =>
      apiFetch(`/api/runs/${runId}/reject-plan`, {
        method: "POST",
        body: JSON.stringify({ reason: "Rejected before execution" }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["chat"] });
      qc.invalidateQueries({ queryKey: qk.runs });
    },
  });

  const cancelRunMutation = useMutation({
    mutationFn: (runId: string) =>
      apiFetch(`/api/runs/${runId}/cancel`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["chat"] });
      qc.invalidateQueries({ queryKey: qk.runs });
    },
  });

  // UI state
  const [activeTab, setActiveTab] = useState<string>("workflow");
  const [mobilePane, setMobilePane] = useState<"chat" | "inspector">("chat");
  const [chatInput, setChatInput] = useState("");
  const [startingUrl, setStartingUrl] = useState("");
  const [allowedDomains, setAllowedDomains] = useState("");
  const [outputFormat, setOutputFormat] = useState<OutputFormat>("markdown");
  const [previewRole, setPreviewRole] = useState<Role | null>(null);
  const [showOptions, setShowOptions] = useState(false);

  const [runFilter, setRunFilter] = useState<"all" | "draft" | "awaiting_approval" | "succeeded" | "failed">("all");
  const [runSearch, setRunSearch] = useState("");
  const [noticeDismissed, setNoticeDismissed] = useState<boolean>(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState("");
  const [toast, setToast] = useState<string | null>(null);
  const [morphGhost, setMorphGhost] = useState<{
    text: string;
    x: number;
    y: number;
    dx: number;
    dy: number;
  } | null>(null);

  const inputRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    try {
      setNoticeDismissed(window.sessionStorage.getItem("bfs_notice_dismissed") === "1");
    } catch {
      // ignore storage failure
    }
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const showToast = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 2600);
  };

  const dismissNotice = () => {
    setNoticeDismissed(true);
    try {
      window.sessionStorage.setItem("bfs_notice_dismissed", "1");
    } catch {
      // ignore
    }
  };

  const applyStarterPreset = (s: StarterPreset, el: HTMLButtonElement) => {
    if (inputRef.current) {
      const sRect = el.getBoundingClientRect();
      const tRect = inputRef.current.getBoundingClientRect();
      if (sRect.width && tRect.width) {
        setMorphGhost({
          text: s.title,
          x: sRect.left,
          y: sRect.top,
          dx: tRect.left + 14 - sRect.left,
          dy: tRect.top + 8 - sRect.top,
        });
        window.setTimeout(() => setMorphGhost(null), 440);
      }
    }
    setChatInput(s.prompt);
    setStartingUrl(s.starting_url || "");
    setAllowedDomains(s.allowed_domains || "");
    setOutputFormat((s.output_format as OutputFormat) || "markdown");
    setPreviewRole(s.preview_role ?? null);
    if (s.starting_url || s.allowed_domains) {
      setShowOptions(true);
    }
    inputRef.current?.focus();
  };

  const handleSend = async (e?: FormEvent) => {
    e?.preventDefault();
    const trimmed = chatInput.trim();
    if (!trimmed || sendMessageMutation.isPending) return;
    const bundle = await sendMessageMutation.mutateAsync({
      threadId: selectedThreadId,
      message: trimmed,
      starting_url: startingUrl.trim() || null,
      allowed_domains: allowedDomains.trim() || null,
      output_format: outputFormat,
      preview_role: previewRole,
    });
    setSelectedThreadId(bundle.thread.thread_id);
    setSelectedRunId(null);
    setPreviewRole(null);
    setChatInput("");
    if (bundle.active_run?.plan) {
      setActiveTab("workflow");
    }
  };

  const handleSignOut = async () => {
    await apiFetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("workflow_auth_token");
    }
    router.push("/login");
    router.refresh();
  };

  const filteredRuns = useMemo(() => {
    const q = runSearch.trim().toLowerCase();
    return (runsData?.runs || []).filter((r) => {
      if (runFilter !== "all" && r.status !== runFilter) return false;
      if (r.archived && runFilter === "all" && !q) return false;
      if (q) {
        const hay = `${r.run_id} ${r.prompt} ${r.plan?.workflow_name || ""}`.toLowerCase();
        return hay.includes(q);
      }
      return true;
    });
  }, [runsData, runFilter, runSearch]);

  const starters = startersData?.starters || [];
  const signalState = activeRun?.status || "idle";
  const signalLabel = (() => {
    if (!activeRun) return "Standby";
    switch (activeRun.status) {
      case "running":
        return "Executing Live";
      case "awaiting_approval":
        return "Approval Gate";
      case "succeeded":
        return "Verified";
      case "failed":
        return "Attention";
      case "cancelled":
        return "Stopped";
      default:
        return "Plan Ready";
    }
  })();

  const isRunActive = activeRun?.status === "running" || activeRun?.status === "awaiting_approval";
  const isRunTerminal = activeRun
    ? ["succeeded", "partially_succeeded", "failed", "cancelled"].includes(activeRun.status)
    : false;
  const hasBlocked = Boolean(activeRun?.plan?.steps?.some((s) => s.permission === "blocked"));

  const resultsBadgeText = activeRun
    ? `${(activeRun.step_results || []).filter((s) => ["succeeded", "partially_succeeded", "failed", "cancelled", "skipped"].includes(s.status)).length}/${(activeRun.step_results || []).length}`
    : "0";

  return (
    <div className="flex h-screen flex-col overflow-hidden">
      {/* Shared-Element Morph Ghost */}
      {morphGhost && (
        <motion.div
          initial={{ x: 0, y: 0, scale: 1, opacity: 0.95 }}
          animate={{ x: morphGhost.dx, y: morphGhost.dy, scale: 0.92, opacity: 0.15 }}
          transition={{ duration: 0.42, ease: [0.16, 1, 0.3, 1] }}
          style={{ left: morphGhost.x, top: morphGhost.y }}
          className="pointer-events-none fixed z-50 rounded-xl border border-[#2563EB] bg-white px-3.5 py-2 text-xs font-bold text-[#0B0F19] shadow-lg"
        >
          {morphGhost.text}
        </motion.div>
      )}

      {/* TOP HEADER */}
      <SiteHeader
        subtitle="Chat naturally to build, approve, execute, and audit verified workflows."
        runState={signalState}
        currentUser={user}
        rightSlot={
          <div className="flex flex-wrap items-center gap-2">
            <Badge
              variant={
                signalState === "running"
                  ? "cobalt"
                  : signalState === "awaiting_approval"
                    ? "amber"
                    : signalState === "succeeded"
                      ? "emerald"
                      : signalState === "failed"
                        ? "destructive"
                        : "default"
              }
            >
              <Activity className={cn("h-3 w-3", signalState === "running" && "animate-pulse")} />
              {signalLabel}
            </Badge>

            <Badge variant="cobalt">Role: {role}</Badge>

            <Popover>
              <PopoverTrigger asChild>
                <Button variant="secondary" size="sm">
                  Environment
                  <ChevronDown className="h-3.5 w-3.5" />
                </Button>
              </PopoverTrigger>
              <PopoverContent>
                <div className="mb-2 flex items-center justify-between font-bold text-[#0B0F19]">
                  <span>Runtime Environment</span>
                  <Badge variant={config?.has_model_credentials ? "emerald" : "default"}>
                    {config?.has_model_credentials ? "Key Active" : "Offline"}
                  </Badge>
                </div>
                <div className="space-y-1.5 text-[11.5px]">
                  <div className="flex justify-between gap-2">
                    <span className="text-[#4E596E]">Provider / Model</span>
                    <code className="font-mono font-semibold">
                      {config?.provider || config?.llm_provider || "auto"}/
                      {config?.model || config?.llm_model || "heuristic"}
                    </code>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[#4E596E]">Browser Mode</span>
                    <code className="font-mono font-semibold">{config?.browser_mode || "local_chromium"}</code>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[#4E596E]">Connector</span>
                    <code className="font-mono font-semibold">
                      {config?.enable_browser_connector !== false ? "Enabled" : "Internal Only"}
                    </code>
                  </div>
                </div>
                {isOwner && (
                  <Button
                    size="sm"
                    variant="default"
                    className="mt-3 w-full"
                    onClick={() => setSettingsOpen(true)}
                  >
                    <Settings className="h-3.5 w-3.5" />
                    Configure API Keys &amp; Models
                  </Button>
                )}
              </PopoverContent>
            </Popover>

            {isOwner && (
              <Button variant="secondary" size="sm" onClick={() => setSettingsOpen(true)}>
                <Settings className="h-3.5 w-3.5 text-[#2563EB]" />
                API Keys &amp; Settings
              </Button>
            )}

            <Link
              href="/demo"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-slate-900/15 bg-white px-2.5 text-xs font-semibold text-[#0B0F19] hover:bg-[#F9FAFB]"
            >
              <Database className="h-3.5 w-3.5 text-[#2563EB]" />
              Business App State
            </Link>

            <Button variant="outline" size="sm" onClick={() => setCmdOpen(true)} title="Command Palette (Ctrl+K)">
              <Command className="h-3.5 w-3.5" />
            </Button>

            {user ? (
              <Popover>
                <PopoverTrigger asChild>
                  <Button variant="secondary" size="sm">
                    <User className="h-3.5 w-3.5 text-[#2563EB]" />
                    {user.full_name}
                    <ChevronDown className="h-3 w-3" />
                  </Button>
                </PopoverTrigger>
                <PopoverContent>
                  <div className="mb-2 border-b border-slate-900/10 pb-2">
                    <div className="font-bold text-[#0B0F19]">{user.full_name}</div>
                    <div className="font-mono text-[11px] text-[#4E596E]">{user.email}</div>
                  </div>
                  <div className="flex flex-col gap-1">
                    {isOwner && (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="justify-start"
                        onClick={() => setSettingsOpen(true)}
                      >
                        <Settings className="h-3.5 w-3.5" />
                        API Keys &amp; Settings
                      </Button>
                    )}
                    <Button
                      variant="ghost"
                      size="sm"
                      className="justify-start text-[#B91C1C] hover:text-[#991B1B]"
                      onClick={handleSignOut}
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Sign Out
                    </Button>
                  </div>
                </PopoverContent>
              </Popover>
            ) : (
              <div className="flex items-center gap-1.5">
                {isOwner && (
                  <Button variant="secondary" size="sm" onClick={() => setSettingsOpen(true)}>
                    <Settings className="h-3.5 w-3.5" />
                    Settings
                  </Button>
                )}
                <Link
                  href="/login?next=/studio"
                  className="inline-flex h-8 items-center rounded-md bg-[#0B0F19] px-3 text-xs font-semibold text-white hover:bg-[#2563EB]"
                >
                  Sign In
                </Link>
              </div>
            )}

            {noticeDismissed && (
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setNoticeDismissed(false)}
                title="Show Local & Data Notice"
              >
                <Info className="h-4 w-4 text-[#2563EB]" />
              </Button>
            )}
          </div>
        }
      />

      {/* DISMISSIBLE NOTICE */}
      {!noticeDismissed && (
        <div className="flex items-center justify-between gap-3 border-b border-slate-900/10 bg-[#EFF6FF] px-5 py-1.5 text-[11.5px] text-[#273043]">
          <div>
            <strong className="mr-1.5 font-mono text-[#1D4ED8]">LOCAL &amp; DATA NOTICE</strong>
            Execution runs locally; internal App Actions operate on isolated per-user SQLite tables,
            and API keys stay strictly inside <code>.env</code>.
          </div>
          <button
            type="button"
            onClick={dismissNotice}
            className="rounded p-1 text-[#4E596E] hover:bg-slate-900/5 hover:text-[#0B0F19] cursor-pointer"
            aria-label="Dismiss notice"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* 3-PANE STUDIO WORKSPACE */}
      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[270px_minmax(0,1fr)_minmax(420px,0.92fr)]">
        {/* LEFT RAIL: CONVERSATIONS & RECENT RUNS */}
        <aside className="hidden min-h-0 flex-col border-r border-slate-900/10 bg-white lg:flex">
          <div className="border-b border-slate-900/8 p-3">
            <Button
              variant="obsidian"
              className="w-full"
              onClick={() => {
                setSelectedThreadId(null);
                setSelectedRunId(null);
              }}
            >
              <MessageSquarePlus className="h-4 w-4" />
              New Workflow Chat
            </Button>
          </div>

          <div className="flex min-h-0 flex-1 flex-col overflow-y-auto p-3 gap-5">
            {/* Conversations */}
            <div>
              <div className="mb-2 flex items-center justify-between">
                <span className="font-mono text-[10.5px] font-bold uppercase tracking-wider text-[#4E596E]">
                  Conversations
                </span>
                <button
                  type="button"
                  onClick={() => qc.invalidateQueries({ queryKey: qk.threads })}
                  className="text-[#4E596E] hover:text-[#0B0F19] cursor-pointer"
                  title="Refresh conversations"
                >
                  <RefreshCw className="h-3 w-3" />
                </button>
              </div>
              <div className="flex flex-col gap-1.5">
                {(threadsData?.threads || []).slice(0, 12).map((t) => (
                  <button
                    key={t.thread_id}
                    type="button"
                    onClick={() => {
                      setSelectedThreadId(t.thread_id);
                      setSelectedRunId(null);
                    }}
                    className={cn(
                      "rounded-lg border p-2 text-left text-xs transition-colors cursor-pointer",
                      selectedThreadId === t.thread_id
                        ? "border-[#2563EB] bg-[#EFF6FF]"
                        : "border-slate-900/8 bg-[#F9FAFB] hover:border-slate-900/20"
                    )}
                  >
                    <div className="truncate font-semibold text-[#0B0F19]">{t.title}</div>
                    <div className="mt-0.5 font-mono text-[10px] text-[#4E596E]">
                      {new Date(t.updated_at).toLocaleString()}
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {/* Recent Runs */}
            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10.5px] font-bold uppercase tracking-wider text-[#4E596E]">
                  Recent Runs
                </span>
                <button
                  type="button"
                  onClick={() => qc.invalidateQueries({ queryKey: qk.runs })}
                  className="text-[#4E596E] hover:text-[#0B0F19] cursor-pointer"
                  title="Refresh runs"
                >
                  <RefreshCw className="h-3 w-3" />
                </button>
              </div>

              <Input
                value={runSearch}
                onChange={(e) => setRunSearch(e.target.value)}
                placeholder="Filter runs..."
                className="h-8 text-xs"
              />

              <select
                value={runFilter}
                onChange={(e) => setRunFilter(e.target.value as typeof runFilter)}
                className="h-8 rounded-lg border border-slate-900/15 bg-white px-2 text-xs"
              >
                <option value="all">All runs</option>
                <option value="draft">Draft</option>
                <option value="awaiting_approval">Needs approval</option>
                <option value="succeeded">Succeeded</option>
                <option value="failed">Failed</option>
              </select>

              <div className="flex flex-col gap-1.5">
                {filteredRuns.slice(0, 15).map((r) => (
                  <button
                    key={r.run_id}
                    type="button"
                    onClick={() => {
                      setSelectedThreadId(null);
                      setSelectedRunId(r.run_id);
                    }}
                    className={cn(
                      "rounded-lg border p-2 text-left text-xs transition-colors cursor-pointer",
                      selectedRunId === r.run_id
                        ? "border-[#2563EB] bg-[#EFF6FF]"
                        : "border-slate-900/8 bg-[#F9FAFB] hover:border-slate-900/20"
                    )}
                  >
                    <div className="truncate font-semibold text-[#0B0F19]">
                      {r.plan?.workflow_name || r.prompt}
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-1">
                      <Badge
                        variant={
                          r.status === "succeeded"
                            ? "emerald"
                            : r.status === "failed"
                              ? "destructive"
                              : r.status === "awaiting_approval"
                                ? "amber"
                                : "default"
                        }
                      >
                        {r.status.replace(/_/g, " ")}
                      </Badge>
                      <span className="font-mono text-[10px] text-[#4E596E]">
                        {new Date(r.created_at).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </aside>

        {/* CENTER PANE: CONVERSATIONAL INTENT CHAT */}
        <section
          className={cn(
            "flex min-h-0 flex-col border-r border-slate-900/10 bg-[#F4F5F7]/65",
            mobilePane !== "chat" && "hidden lg:flex"
          )}
        >
          {/* Thread Header */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-900/10 bg-white px-5 py-3">
            <div>
              <h2 className="font-[family-name:var(--font-display)] text-base font-bold text-[#0B0F19]">
                {threadBundleQuery.data?.thread.title || "New Workflow Chat"}
              </h2>
              <p className="font-mono text-[11px] text-[#4E596E]">
                {threadBundleQuery.data
                  ? `Thread ${threadBundleQuery.data.thread.thread_id} · ${threadBundleQuery.data.thread.created_by}`
                  : "Express a goal; I will plan an inspectable shortest-path flowchart and wait for your approval."}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {activeRun && (
                <Badge
                  variant={
                    activeRun.status === "succeeded"
                      ? "emerald"
                      : activeRun.status === "awaiting_approval"
                        ? "amber"
                        : activeRun.status === "failed"
                          ? "destructive"
                          : "cobalt"
                  }
                >
                  {activeRun.status.replace(/_/g, " ")}
                </Badge>
              )}
              {isRunActive && activeRun && (
                <Button
                  size="sm"
                  variant="destructive"
                  onClick={() => cancelRunMutation.mutate(activeRun.run_id)}
                >
                  <Square className="h-3 w-3" />
                  Stop
                </Button>
              )}
            </div>
          </div>

          {/* Chat Message Stream or Starter Welcome Deck */}
          <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
            {messages.length === 0 ? (
              <div className="mx-auto max-w-[680px] py-6">
                <div className="text-center">
                  <h3 className="font-[family-name:var(--font-display)] text-2xl font-bold tracking-[-0.03em] text-[#0B0F19]">
                    What would you like the app to do?
                  </h3>
                  <p className="mx-auto mt-1.5 max-w-[54ch] text-xs leading-relaxed text-[#4E596E]">
                    Express a goal across internal payments, reports, and product catalog — or use
                    the optional browser connector. Every plan checks permissions, pauses at risk
                    gates, verifies state diffs, and writes tamper-evident audit logs.
                  </p>
                </div>

                <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {starters.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={(e) => applyStarterPreset(s, e.currentTarget)}
                      className={cn(
                        "group relative overflow-hidden rounded-xl border border-slate-900/10 bg-white p-0 text-left shadow-[0_1px_2px_rgba(11,15,25,0.04),inset_0_1px_0_rgba(255,255,255,0.92)] transition-all hover:border-[#2563EB]/45 hover:shadow-md cursor-pointer",
                        s.browser_only && "sm:col-span-2"
                      )}
                    >
                      <div className="relative p-4 transition-transform duration-200 group-hover:-translate-y-0.5">
                        {/* Snapping Corner Brackets */}
                        <span
                          aria-hidden="true"
                          className="pointer-events-none absolute inset-2 opacity-35 transition-all duration-200 group-hover:inset-1.5 group-hover:opacity-100"
                          style={{
                            background:
                              "linear-gradient(#2563EB,#2563EB) 0 0/8px 1.5px no-repeat, linear-gradient(#2563EB,#2563EB) 0 0/1.5px 8px no-repeat, linear-gradient(#2563EB,#2563EB) 100% 0/8px 1.5px no-repeat, linear-gradient(#2563EB,#2563EB) 100% 0/1.5px 8px no-repeat, linear-gradient(#2563EB,#2563EB) 0 100%/8px 1.5px no-repeat, linear-gradient(#2563EB,#2563EB) 0 100%/1.5px 8px no-repeat, linear-gradient(#2563EB,#2563EB) 100% 100%/8px 1.5px no-repeat, linear-gradient(#2563EB,#2563EB) 100% 100%/1.5px 8px no-repeat",
                          }}
                        />
                        <div className="flex items-center gap-2 text-xs font-bold text-[#0B0F19]">
                          <CornerDownRight className="h-3.5 w-3.5 text-[#2563EB]" />
                          {s.title}
                        </div>
                        <p className="mt-1 text-[11.5px] text-[#4E596E]">{s.subtitle}</p>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m) => {
                const isUser = m.role === "user";
                const isProposal =
                  !isUser &&
                  m.metadata?.kind === "workflow_proposal" &&
                  activeRun?.run_id === m.run_id &&
                  activeRun?.status === "draft" &&
                  activeRun?.plan &&
                  !activeRun.plan.needs_clarification;

                const isClarify =
                  !isUser &&
                  activeRun?.run_id === m.run_id &&
                  activeRun?.status === "draft" &&
                  activeRun?.plan?.needs_clarification;

                return (
                  <div
                    key={m.message_id}
                    className={cn(
                      "flex flex-col",
                      isUser ? "items-end" : "items-start"
                    )}
                  >
                    <div className="mb-1 flex items-center gap-2 text-[11px] text-[#4E596E]">
                      <span className="font-bold text-[#0B0F19]">
                        {isUser ? "You" : "BrowserFlow"}
                      </span>
                      <span className="font-mono">
                        {new Date(m.created_at).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </span>
                    </div>

                    <div
                      className={cn(
                        "max-w-[92%] rounded-2xl px-4 py-3 text-[13px] leading-relaxed shadow-xs",
                        isUser
                          ? "bg-[#2563EB] text-white"
                          : "w-full border border-slate-900/10 bg-white text-[#0B0F19]"
                      )}
                    >
                      {isUser ? (
                        <div className="whitespace-pre-wrap">{m.content}</div>
                      ) : (
                        <SafeMarkdown content={m.content} />
                      )}

                      {isProposal && activeRun && (
                        <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-900/8 pt-3">
                          <Button
                            size="sm"
                            disabled={approveAndRunMutation.isPending || hasBlocked}
                            onClick={() => approveAndRunMutation.mutate(activeRun.run_id)}
                          >
                            <Play className="h-3.5 w-3.5" />
                            Approve &amp; Run
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => {
                              setActiveTab("workflow");
                              setMobilePane("inspector");
                            }}
                          >
                            Inspect Flowchart
                          </Button>
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => rejectPlanMutation.mutate(activeRun.run_id)}
                          >
                            Reject
                          </Button>
                        </div>
                      )}

                      {isClarify && activeRun?.plan?.clarification?.options && (
                        <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-900/8 pt-3">
                          {activeRun.plan.clarification.options.map((opt) => (
                            <Button
                              key={opt.value}
                              size="sm"
                              variant="secondary"
                              onClick={() =>
                                sendMessageMutation.mutate({
                                  threadId: selectedThreadId,
                                  message: opt.value,
                                  output_format: outputFormat,
                                })
                              }
                            >
                              {opt.label}
                            </Button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* STICKY APPROVAL GATE DOCK */}
          {activeRun?.pending_approval && activeRun.status === "awaiting_approval" && (
            <div className="border-t-2 border-[#F59E0B] bg-[#FFFBEB] px-5 py-3 shadow-md">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Badge variant="amber">
                  <ShieldAlert className="h-3 w-3" />
                  {(activeRun.pending_approval.risk_level || "consequential").toUpperCase()} ·
                  Approval Required
                </Badge>
                <span className="font-mono text-[11px] text-[#4E596E]">
                  Step {activeRun.pending_approval.step_id} · Target:{" "}
                  <code>{activeRun.pending_approval.target_site}</code>
                </span>
              </div>

              <div className="mt-2 rounded-lg border border-[#F59E0B]/40 bg-white px-3 py-2 font-mono text-xs text-[#0B0F19]">
                {activeRun.pending_approval.proposed_action}
              </div>

              <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] sm:grid-cols-4">
                <div>
                  <span className="block text-[#4E596E]">Target Record</span>
                  <strong className="font-mono">
                    {activeRun.pending_approval.target_record || activeRun.pending_approval.target_site}
                  </strong>
                </div>
                {activeRun.pending_approval.before_after_preview && (
                  <div>
                    <span className="block text-[#4E596E]">Before -&gt; After</span>
                    <strong className="font-mono">
                      {String(activeRun.pending_approval.before_after_preview.before ?? "before")} -&gt;{" "}
                      {String(activeRun.pending_approval.before_after_preview.after ?? "after")}
                    </strong>
                  </div>
                )}
                {activeRun.pending_approval.amount_usd != null && (
                  <div>
                    <span className="block text-[#4E596E]">Amount</span>
                    <strong className="font-mono tabular-nums">
                      ${Number(activeRun.pending_approval.amount_usd).toFixed(2)}
                    </strong>
                  </div>
                )}
                <div>
                  <span className="block text-[#4E596E]">Acting Role</span>
                  <strong className="font-mono">
                    {activeRun.pending_approval.acting_role || role}
                  </strong>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap gap-2">
                <HoldApproveButton
                  requiresHold={activeRun.pending_approval.risk_level === "consequential"}
                  disabled={actionDecisionMutation.isPending}
                  onApprove={() =>
                    actionDecisionMutation.mutate({
                      runId: activeRun.run_id,
                      approvalId: activeRun.pending_approval!.approval_id,
                      decision: "approve",
                    })
                  }
                />
                <Button
                  size="sm"
                  variant="destructive"
                  disabled={actionDecisionMutation.isPending}
                  onClick={() =>
                    actionDecisionMutation.mutate({
                      runId: activeRun.run_id,
                      approvalId: activeRun.pending_approval!.approval_id,
                      decision: "reject",
                    })
                  }
                >
                  Reject &amp; Stop
                </Button>
              </div>
            </div>
          )}

          {/* COMPOSER */}
          <form
            onSubmit={handleSend}
            className="border-t border-slate-900/10 bg-white px-5 py-3"
          >
            {showOptions && config?.enable_browser_connector && (
              <div className="mb-3 grid grid-cols-1 gap-2.5 rounded-xl border border-slate-900/10 bg-[#F9FAFB] p-3 text-xs sm:grid-cols-3">
                <div>
                  <label className="mb-1 block font-semibold text-[#273043]">Starting URL</label>
                  <Input
                    value={startingUrl}
                    onChange={(e) => setStartingUrl(e.target.value)}
                    placeholder="https://www.amazon.com"
                    className="h-8 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-[#273043]">Allowed domains</label>
                  <Input
                    value={allowedDomains}
                    onChange={(e) => setAllowedDomains(e.target.value)}
                    placeholder="amazon.com, *.amazon.com"
                    className="h-8 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-[#273043]">Output format</label>
                  <select
                    value={outputFormat}
                    onChange={(e) => setOutputFormat(e.target.value as OutputFormat)}
                    className="h-8 w-full rounded-lg border border-slate-900/15 bg-white px-2 text-xs"
                  >
                    <option value="markdown">Markdown</option>
                    <option value="table_and_summary">Table And Summary</option>
                    <option value="json">JSON</option>
                    <option value="text">Text</option>
                  </select>
                </div>
              </div>
            )}

            <div className="rounded-xl border border-slate-900/15 bg-white p-2 focus-within:border-[#2563EB] focus-within:ring-2 focus-within:ring-[#2563EB]/20">
              <textarea
                id="chat-input"
                ref={inputRef}
                rows={2}
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder="Message BrowserFlow... e.g. 'Find why payment PAY-1002 failed' or 'Prepare a report using last month's data'"
                className="w-full resize-none border-0 bg-transparent px-1.5 py-1 text-[13px] text-[#0B0F19] outline-none placeholder:text-[#4E596E]/70"
              />
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                {config?.enable_browser_connector ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => setShowOptions((v) => !v)}
                  >
                    <SlidersHorizontal className="h-3.5 w-3.5" />
                    URL / Domain Options
                  </Button>
                ) : (
                  <span />
                )}

                {sendMessageMutation.isError && (
                  <span className="text-xs font-medium text-[#B91C1C]">
                    {sendMessageMutation.error.message}
                  </span>
                )}

                <Button
                  id="chat-send-btn"
                  type="submit"
                  disabled={sendMessageMutation.isPending || !chatInput.trim()}
                >
                  <span>{sendMessageMutation.isPending ? "Planning..." : "Send"}</span>
                  <span className="inline-flex items-end gap-0.5 h-3" aria-hidden="true">
                    <i className={cn("block w-0.5 rounded-full bg-white/75 h-1.5", signalState === "running" && "animate-pulse bg-[#10B981] h-3")} />
                    <i className={cn("block w-0.5 rounded-full bg-white/90 h-2.5", signalState === "running" && "animate-pulse bg-[#10B981]")} />
                    <i className={cn("block w-0.5 rounded-full bg-white/75 h-1.5", signalState === "running" && "animate-pulse bg-[#10B981] h-2.5")} />
                  </span>
                  <Send className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          </form>
        </section>

        {/* RIGHT INSPECTOR PANE */}
        <aside
          className={cn(
            "flex min-h-0 flex-col bg-[#F9FAFB]",
            mobilePane !== "inspector" && "hidden lg:flex"
          )}
        >
          <Tabs
            value={activeTab}
            onValueChange={setActiveTab}
            className="flex min-h-0 flex-1 flex-col"
          >
            <TabsList className="w-full justify-start overflow-x-auto">
              {TAB_LIST.map((tab) => {
                const active = activeTab === tab.id;
                const count =
                  tab.id === "workflow"
                    ? activeRun?.plan?.steps?.length ?? 0
                    : tab.id === "results"
                      ? resultsBadgeText
                      : tab.id === "audit"
                        ? auditEvents.length
                        : null;
                return (
                  <TabsTrigger key={tab.id} value={tab.id}>
                    {active && (
                      <motion.span
                        layoutId="studio-inspector-pill"
                        transition={{ type: "spring", stiffness: 300, damping: 25 }}
                        className="absolute inset-0 -z-10 rounded-lg border border-[#2563EB]/25 bg-[#EFF6FF]"
                      />
                    )}
                    <span>{tab.label}</span>
                    {count !== null && (
                      <span className="rounded-full border border-slate-900/10 bg-white px-1.5 py-0 font-mono text-[10.5px] tabular-nums">
                        {count}
                      </span>
                    )}
                  </TabsTrigger>
                );
              })}
            </TabsList>

            <TabsContent value="workflow" className="p-4">
              {activeRun?.plan ? (
                <div className="flex flex-col gap-3">
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      disabled={
                        isRunActive ||
                        isRunTerminal ||
                        activeRun.plan.needs_clarification ||
                        hasBlocked ||
                        approveAndRunMutation.isPending
                      }
                      onClick={() => approveAndRunMutation.mutate(activeRun.run_id)}
                    >
                      <Play className="h-3.5 w-3.5" />
                      Approve &amp; Execute
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={isRunActive || isRunTerminal}
                      onClick={() => rejectPlanMutation.mutate(activeRun.run_id)}
                    >
                      Reject Plan
                    </Button>
                  </div>
                  <FlowchartCanvas
                    run={activeRun}
                    isSavingPlan={updatePlanMutation.isPending}
                    onSavePlan={async (nextPlan: WorkflowPlan) => {
                      await updatePlanMutation.mutateAsync({
                        runId: activeRun.run_id,
                        plan: nextPlan,
                      });
                      showToast("Workflow plan updated");
                    }}
                  />
                </div>
              ) : (
                <div className="p-10 text-center text-xs text-[#4E596E]">
                  <p className="font-semibold text-[#0B0F19]">No Workflow Proposed Yet</p>
                  <p className="mt-1">
                    Send an intent in the chat composer or select a starter preset to generate an
                    inspectable flowchart.
                  </p>
                </div>
              )}
            </TabsContent>

            <TabsContent value="results" className="p-4">
              <ResultsPane
                run={activeRun}
                onEditWorkflow={() => setActiveTab("workflow")}
                onAskStep={(sid) => {
                  setChatInput(`Step ${sid} failed — how should I modify or recover it?`);
                  setMobilePane("chat");
                  inputRef.current?.focus();
                }}
                onFollowUp={(prompt) => {
                  setChatInput(prompt);
                  setMobilePane("chat");
                  inputRef.current?.focus();
                }}
                onToast={showToast}
              />
            </TabsContent>

            <TabsContent value="appstate" className="p-4">
              <AppStatePane run={activeRun} />
            </TabsContent>

            <TabsContent value="audit" className="p-4">
              <AuditTrailPane
                runId={activeRun?.run_id ?? null}
                events={auditEvents}
              />
            </TabsContent>
          </Tabs>
        </aside>
      </div>

      {/* MOBILE BOTTOM NAVIGATION (390px) */}
      <nav
        aria-label="Mobile Studio Navigation"
        className="grid grid-cols-5 border-t border-slate-900/12 bg-white lg:hidden"
      >
        <button
          type="button"
          onClick={() => setMobilePane("chat")}
          className={cn(
            "py-2.5 text-[11px] font-semibold",
            mobilePane === "chat" ? "text-[#2563EB] border-t-2 border-[#2563EB]" : "text-[#4E596E]"
          )}
        >
          Chat
        </button>
        {TAB_LIST.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => {
              setMobilePane("inspector");
              setActiveTab(t.id);
            }}
            className={cn(
              "py-2.5 text-[11px] font-semibold",
              mobilePane === "inspector" && activeTab === t.id
                ? "text-[#2563EB] border-t-2 border-[#2563EB]"
                : "text-[#4E596E]"
            )}
          >
            {t.id === "audit" ? "Audit" : t.label}
          </button>
        ))}
      </nav>

      {/* COMMAND PALETTE (Ctrl+K) */}
      <Dialog open={cmdOpen} onOpenChange={setCmdOpen}>
        <DialogContent title="Command Palette" className="p-0 overflow-hidden">
          <div className="border-b border-slate-900/10 px-4 py-3">
            <input
              type="search"
              autoFocus
              value={cmdQuery}
              onChange={(e) => setCmdQuery(e.target.value)}
              placeholder="Jump to pane, reset workspace, or switch run..."
              className="w-full text-sm outline-none"
            />
          </div>
          <div className="max-h-72 overflow-y-auto divide-y divide-slate-900/8 text-xs">
            {[
              {
                label: "New Workflow Chat",
                action: () => {
                  setSelectedThreadId(null);
                  setSelectedRunId(null);
                },
              },
              { label: "Inspect Live App State", action: () => setActiveTab("appstate") },
              { label: "Open Audit Trail", action: () => setActiveTab("audit") },
              {
                label: "Reset Demo Workspace Data",
                action: async () => {
                  await demoResetMutation.mutateAsync();
                  showToast("Workspace database reset to seeded state");
                },
              },
            ]
              .filter((c) => c.label.toLowerCase().includes(cmdQuery.toLowerCase()))
              .map((cmd) => (
                <button
                  key={cmd.label}
                  type="button"
                  onClick={() => {
                    cmd.action();
                    setCmdOpen(false);
                  }}
                  className="flex w-full items-center justify-between px-4 py-3 text-left font-semibold hover:bg-[#EFF6FF] cursor-pointer"
                >
                  <span>{cmd.label}</span>
                  <span className="font-mono text-[10px] text-[#4E596E]">CMD</span>
                </button>
              ))}
          </div>
        </DialogContent>
      </Dialog>

      <SettingsDialog open={settingsOpen} onOpenChange={setSettingsOpen} isOwner={isOwner} />

      {toast && (
        <div className="fixed bottom-16 right-5 z-50 rounded-xl bg-[#0B0F19] px-4 py-2 text-xs font-semibold text-white shadow-lg">
          {toast}
        </div>
      )}
    </div>
  );
}
