"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Eye, EyeOff, KeyRound, Play, Save, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { qk, useSettingsQuery } from "@/lib/queries";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, Switch } from "@/components/ui/primitives";

const PROVIDER_KEYS = [
  { env: "OPENAI_API_KEY", label: "OpenAI API Key", placeholder: "sk-..." },
  { env: "ANTHROPIC_API_KEY", label: "Anthropic (Claude) API Key", placeholder: "sk-ant-..." },
  { env: "GOOGLE_API_KEY", label: "Google API Key (GOOGLE_API_KEY)", placeholder: "AIza..." },
  { env: "GEMINI_API_KEY", label: "Gemini API Key (GEMINI_API_KEY)", placeholder: "AIza..." },
  { env: "BROWSER_USE_API_KEY", label: "Browser Use Cloud API Key", placeholder: "bu_..." },
] as const;

export function SettingsDialog({
  open,
  onOpenChange,
  isOwner,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  isOwner: boolean;
}) {
  const qc = useQueryClient();
  const { data: settingsData } = useSettingsQuery(open && isOwner);

  const [llmProvider, setLlmProvider] = useState("auto");
  const [llmModel, setLlmModel] = useState("");
  const [openaiBaseUrl, setOpenaiBaseUrl] = useState("");
  const [browserMode, setBrowserMode] = useState("local_chromium");
  const [plannerMode, setPlannerMode] = useState("auto");
  const [browserPath, setBrowserPath] = useState("");

  const [maxWfSteps, setMaxWfSteps] = useState(8);
  const [maxBuSteps, setMaxBuSteps] = useState(12);
  const [stepTimeout, setStepTimeout] = useState(120);
  const [runTimeout, setRunTimeout] = useState(480);

  const [keyValues, setKeyValues] = useState<Record<string, string>>({});
  const [showKey, setShowKey] = useState<Record<string, boolean>>({});
  const [clearKeys, setClearKeys] = useState<Set<string>>(new Set());

  const [browserHeadless, setBrowserHeadless] = useState(true);
  const [autoApproveLowWrite, setAutoApproveLowWrite] = useState(true);
  const [enableBrowserConnector, setEnableBrowserConnector] = useState(true);
  const [allowLocalhost, setAllowLocalhost] = useState(false);
  const [anonymizedTelemetry, setAnonymizedTelemetry] = useState(false);

  const [testResult, setTestResult] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!settingsData?.values) return;
    const v = settingsData.values;
    setLlmProvider(v.llm_provider || "auto");
    setLlmModel(v.llm_model || "");
    setOpenaiBaseUrl(v.openai_base_url || "");
    setBrowserMode(v.browser_mode || "local_chromium");
    setPlannerMode(v.planner_mode || "auto");
    setBrowserPath(v.browser_executable_path || "");
    setMaxWfSteps(v.max_workflow_steps ?? 8);
    setMaxBuSteps(v.max_browser_steps_per_step ?? 12);
    setStepTimeout(v.step_timeout_seconds ?? 120);
    setRunTimeout(v.run_timeout_seconds ?? 480);
    setBrowserHeadless(Boolean(v.browser_headless));
    setAutoApproveLowWrite(v.auto_approve_low_write !== false);
    setEnableBrowserConnector(v.enable_browser_connector !== false);
    setAllowLocalhost(Boolean(v.allow_localhost_targets));
    setAnonymizedTelemetry(Boolean(v.anonymized_telemetry));
    setClearKeys(new Set());
  }, [settingsData]);

  const saveMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          llm_provider: llmProvider,
          llm_model: llmModel.trim(),
          openai_base_url: openaiBaseUrl.trim(),
          openai_api_key: keyValues.OPENAI_API_KEY?.trim() || null,
          anthropic_api_key: keyValues.ANTHROPIC_API_KEY?.trim() || null,
          google_api_key: keyValues.GOOGLE_API_KEY?.trim() || null,
          gemini_api_key: keyValues.GEMINI_API_KEY?.trim() || null,
          browser_use_api_key: keyValues.BROWSER_USE_API_KEY?.trim() || null,
          clear_keys: Array.from(clearKeys),
          browser_mode: browserMode,
          planner_mode: plannerMode,
          browser_executable_path: browserPath.trim(),
          max_workflow_steps: Number(maxWfSteps) || 8,
          max_browser_steps_per_step: Number(maxBuSteps) || 12,
          step_timeout_seconds: Number(stepTimeout) || 120,
          run_timeout_seconds: Number(runTimeout) || 480,
          browser_headless: browserHeadless,
          auto_approve_low_write: autoApproveLowWrite,
          enable_browser_connector: enableBrowserConnector,
          allow_localhost_targets: allowLocalhost,
          anonymized_telemetry: anonymizedTelemetry,
        }),
      }),
    onSuccess: () => {
      setKeyValues({});
      setClearKeys(new Set());
      setSaveMessage("Settings & API keys saved to .env and applied live.");
      qc.invalidateQueries({ queryKey: qk.config });
      qc.invalidateQueries({ queryKey: qk.settings });
      qc.invalidateQueries({ queryKey: qk.starters });
    },
  });

  const testMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ browser_ready: boolean; browser_detail: string; model_ready: boolean; model_detail: string }>(
        "/api/settings/test",
        { method: "POST" }
      ),
    onSuccess: (res) => {
      setTestResult(
        `Browser: ${res.browser_ready ? "Ready" : "Not Ready"} (${res.browser_detail}) · Model: ${res.model_ready ? "Ready" : "Needs Setup"} (${res.model_detail})`
      );
    },
  });

  const handleSave = (e: FormEvent) => {
    e.preventDefault();
    setSaveMessage(null);
    saveMutation.mutate();
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="Environment, API Keys & Runtime Settings" className="max-h-[90vh] w-[min(640px,95vw)] overflow-y-auto">
        <div className="border-b border-slate-900/10 bg-[#F9FAFB] px-5 py-4">
          <div className="flex items-center gap-2 font-[family-name:var(--font-display)] text-base font-bold text-[#0B0F19]">
            <KeyRound className="h-4 w-4 text-[#2563EB]" />
            Environment, API Keys &amp; Runtime Settings
          </div>
          <p className="mt-0.5 text-xs text-[#4E596E]">
            Configure multiple AI providers, switch models or local OpenAI-compatible URLs (Ollama/OpenRouter), and apply live to <code>.env</code> without restarting.
          </p>
        </div>

        {!isOwner ? (
          <div className="p-5 text-xs text-[#7F1D1D]">
            Owner role is required to view or modify runtime settings and API keys.
          </div>
        ) : (
          <form onSubmit={handleSave} className="flex flex-col gap-4 p-5 text-xs">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-semibold text-[#273043]">Active LLM Provider</label>
                <select
                  value={llmProvider}
                  onChange={(e) => setLlmProvider(e.target.value)}
                  className="h-9 w-full rounded-lg border border-slate-900/15 bg-white px-2.5"
                >
                  <option value="auto">Auto (first configured key)</option>
                  <option value="openai">OpenAI / Compatible</option>
                  <option value="anthropic">Anthropic (Claude)</option>
                  <option value="google">Google (Gemini)</option>
                  <option value="browser-use">Browser Use Cloud</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block font-semibold text-[#273043]">Model Override</label>
                <Input value={llmModel} onChange={(e) => setLlmModel(e.target.value)} placeholder="e.g. gpt-4o, claude-sonnet-4-5, gemini-2.5-flash" />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block font-semibold text-[#273043]">
                  OpenAI-Compatible Base URL <span className="font-normal text-[#4E596E]">(optional, e.g. Ollama/OpenRouter/vLLM)</span>
                </label>
                <Input type="url" value={openaiBaseUrl} onChange={(e) => setOpenaiBaseUrl(e.target.value)} placeholder="https://api.openai.com/v1" />
              </div>
            </div>

            {/* ALL 5 API KEY INPUTS WITH MASKED BADGES, SHOW/HIDE & CLEAR */}
            <div className="flex flex-col gap-2.5 border-t border-slate-900/8 pt-3">
              <div className="font-bold text-[#0B0F19]">Provider API Credentials</div>
              {PROVIDER_KEYS.map(({ env, label, placeholder }) => {
                const status = settingsData?.keys?.[env];
                const isMarkedClear = clearKeys.has(env);
                const visible = Boolean(showKey[env]);
                return (
                  <div key={env} className="rounded-lg border border-slate-900/10 bg-[#F9FAFB] p-2.5">
                    <div className="mb-1.5 flex items-center justify-between gap-2">
                      <label className="font-semibold text-[#273043]">{label}</label>
                      {isMarkedClear ? (
                        <Badge variant="amber">Pending clear</Badge>
                      ) : status?.configured ? (
                        <Badge variant="emerald">Configured ({status.masked})</Badge>
                      ) : (
                        <Badge>Not set</Badge>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Input
                        type={visible ? "text" : "password"}
                        autoComplete="off"
                        placeholder={placeholder}
                        value={keyValues[env] || ""}
                        onChange={(e) => {
                          const val = e.target.value;
                          setKeyValues((prev) => ({ ...prev, [env]: val }));
                          if (val) {
                            setClearKeys((prev) => {
                              const next = new Set(prev);
                              next.delete(env);
                              return next;
                            });
                          }
                        }}
                        className="h-8 bg-white font-mono text-[11.5px]"
                      />
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => setShowKey((prev) => ({ ...prev, [env]: !prev[env] }))}
                        title={visible ? "Hide" : "Show"}
                      >
                        {visible ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setKeyValues((prev) => ({ ...prev, [env]: "" }));
                          setClearKeys((prev) => {
                            const next = new Set(prev);
                            if (next.has(env)) next.delete(env);
                            else next.add(env);
                            return next;
                          });
                        }}
                        title="Clear key from .env"
                      >
                        <Trash2 className="h-3.5 w-3.5 text-[#B91C1C]" />
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* BROWSER & EXECUTION LIMITS */}
            <div className="grid grid-cols-1 gap-3 border-t border-slate-900/8 pt-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-semibold text-[#273043]">Browser Mode</label>
                <select
                  value={browserMode}
                  onChange={(e) => setBrowserMode(e.target.value)}
                  className="h-9 w-full rounded-lg border border-slate-900/15 bg-white px-2.5"
                >
                  <option value="local_chromium">local_chromium (Isolated Chrome/Edge)</option>
                  <option value="local_chrome_attach">local_chrome_attach (Attach CDP)</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block font-semibold text-[#273043]">Planner Mode</label>
                <select
                  value={plannerMode}
                  onChange={(e) => setPlannerMode(e.target.value)}
                  className="h-9 w-full rounded-lg border border-slate-900/15 bg-white px-2.5"
                >
                  <option value="auto">auto (Action Graph + LLM)</option>
                  <option value="llm">llm only</option>
                  <option value="heuristic">heuristic only (offline)</option>
                </select>
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block font-semibold text-[#273043]">Custom Browser Executable Path</label>
                <Input value={browserPath} onChange={(e) => setBrowserPath(e.target.value)} placeholder="Auto-detect Chrome, Chromium, or Edge" />
              </div>
              <div>
                <label className="mb-1 block font-semibold text-[#273043]">Max Workflow Steps</label>
                <Input type="number" min={1} max={25} value={maxWfSteps} onChange={(e) => setMaxWfSteps(Number(e.target.value))} />
              </div>
              <div>
                <label className="mb-1 block font-semibold text-[#273043]">Max Browser Actions / Step</label>
                <Input type="number" min={1} max={50} value={maxBuSteps} onChange={(e) => setMaxBuSteps(Number(e.target.value))} />
              </div>
              <div>
                <label className="mb-1 block font-semibold text-[#273043]">Step Timeout (sec)</label>
                <Input type="number" min={10} max={900} value={stepTimeout} onChange={(e) => setStepTimeout(Number(e.target.value))} />
              </div>
              <div>
                <label className="mb-1 block font-semibold text-[#273043]">Run Timeout (sec)</label>
                <Input type="number" min={30} max={3600} value={runTimeout} onChange={(e) => setRunTimeout(Number(e.target.value))} />
              </div>
            </div>

            <div className="flex flex-col gap-2.5 border-t border-slate-900/8 pt-3">
              <label className="flex items-center justify-between gap-3">
                <span>Enable optional external browser connector</span>
                <Switch checked={enableBrowserConnector} onCheckedChange={setEnableBrowserConnector} />
              </label>
              <label className="flex items-center justify-between gap-3">
                <span>Auto-approve low-write actions (reports &amp; review flags)</span>
                <Switch checked={autoApproveLowWrite} onCheckedChange={setAutoApproveLowWrite} />
              </label>
              <label className="flex items-center justify-between gap-3">
                <span>Run local Chromium headless</span>
                <Switch checked={browserHeadless} onCheckedChange={setBrowserHeadless} />
              </label>
              <label className="flex items-center justify-between gap-3">
                <span>Allow localhost targets (testing only)</span>
                <Switch checked={allowLocalhost} onCheckedChange={setAllowLocalhost} />
              </label>
              <label className="flex items-center justify-between gap-3">
                <span>Enable Browser Use anonymized telemetry</span>
                <Switch checked={anonymizedTelemetry} onCheckedChange={setAnonymizedTelemetry} />
              </label>
            </div>

            {testResult && (
              <div className="rounded-lg border border-[#2563EB]/25 bg-[#EFF6FF] p-2.5 text-[11.5px] text-[#0B0F19]">
                {testResult}
              </div>
            )}
            {saveMessage && (
              <div className="flex items-center gap-1.5 rounded-lg border border-[#10B981]/35 bg-[#ECFDF5] p-2.5 text-[11.5px] text-[#065F46]">
                <CheckCircle2 className="h-4 w-4" />
                {saveMessage}
              </div>
            )}
            {saveMutation.isError && (
              <div className="rounded-lg border border-[#B91C1C]/30 bg-[#FEF2F2] p-2.5 text-[11.5px] text-[#7F1D1D]">
                {saveMutation.error.message}
              </div>
            )}

            <div className="flex flex-wrap justify-between gap-2 border-t border-slate-900/8 pt-3">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => testMutation.mutate()}
                disabled={testMutation.isPending}
              >
                <Play className="h-3.5 w-3.5" />
                {testMutation.isPending ? "Testing..." : "Test Browser & Model"}
              </Button>
              <Button type="submit" size="sm" disabled={saveMutation.isPending}>
                <Save className="h-3.5 w-3.5" />
                {saveMutation.isPending ? "Saving..." : "Save Settings to .env"}
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
