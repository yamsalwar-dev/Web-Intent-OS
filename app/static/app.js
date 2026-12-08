(function () {
  let currentThreadId = null;
  let currentRun = null;
  let currentAuditEvents = [];
  let allRuns = [];
  let allThreads = [];
  let availableActions = [];
  let pollTimer = null;
  let editorMode = "visual";
  let workflowViewMode = "diagram";
  let selectedStepId = null;
  let pendingClearKeys = new Set();
  let showRawOutput = false;
  let activePreviewRole = null;
  let lastAnnouncedRunState = "";
  let lastAuditCount = 0;
  let lastCascadedRunKey = "";

  const PRESETS = {
    payment: {
      prompt: "Find why payment PAY-1002 failed",
      starting_url: "",
      allowed_domains: "",
      output_format: "markdown",
    },
    report: {
      prompt: "Prepare a report using last month's data",
      starting_url: "",
      allowed_domains: "",
      output_format: "table_and_summary",
    },
    catalog_compare: {
      prompt: "Compare Sony WH-1000XM5, Bose QC Ultra, and Apple AirPods Max from the product catalog",
      starting_url: "",
      allowed_domains: "",
      output_format: "table_and_summary",
    },
    viewer_refund: {
      prompt: "Refund payment PAY-1002",
      starting_url: "",
      allowed_domains: "",
      output_format: "markdown",
      preview_role: "viewer",
    },
    amazon: {
      prompt:
        "I want to search for Sony WH-1000XM5 headphones on Amazon, collect the top 3 results with current prices, ratings, and exact product URLs, then recommend the best option. Do not sign up, add to cart, or purchase anything.",
      starting_url: "https://www.amazon.com",
      allowed_domains: "amazon.com, *.amazon.com",
      output_format: "table_and_summary",
    },
    compare: {
      prompt:
        "Compare Product A, Product B, and Product C. Visit their official product and pricing pages, collect current prices, key features, and source URLs, then give me a comparison table and explain which is best for a small team. Do not sign up, purchase anything, or submit forms.",
      starting_url: "",
      allowed_domains: "producta.example.com, productb.example.com, productc.example.com",
      output_format: "table_and_summary",
    },
    summarize: {
      prompt:
        "Visit the target page, summarize the core capabilities, pricing overview if public, and key documentation links with exact source URLs.",
      starting_url: "https://example.com",
      allowed_domains: "example.com",
      output_format: "markdown",
    },
    form: {
      prompt:
        "Open the contact form, inspect the fields, fill Name='Alex Rivera', Email='alex@example.com', Message='Requesting team pricing info', and submit the form.",
      starting_url: "https://example.com/contact",
      allowed_domains: "example.com",
      output_format: "markdown",
    },
  };

  const els = {
    newChatBtn: document.getElementById("new-chat-btn"),
    refreshThreadsBtn: document.getElementById("refresh-threads-btn"),
    threadsList: document.getElementById("threads-list"),
    refreshRunsBtn: document.getElementById("refresh-runs-btn"),
    historySearch: document.getElementById("history-search"),
    runsStatusFilter: document.getElementById("runs-status-filter"),
    runsHistoryList: document.getElementById("runs-history-list"),

    chatThreadTitle: document.getElementById("chat-thread-title"),
    chatThreadMeta: document.getElementById("chat-thread-meta"),
    chatMessages: document.getElementById("chat-messages"),
    chatWelcome: document.getElementById("chat-welcome"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
    chatSendBtn: document.getElementById("chat-send-btn"),
    chatError: document.getElementById("chat-error"),
    toggleOptionsBtn: document.getElementById("toggle-options-btn"),
    chatOptionsWrap: document.getElementById("chat-options-wrap"),
    chatOptionsPanel: document.getElementById("chat-options-panel"),
    startingUrlInput: document.getElementById("starting-url-input"),
    allowedDomainsInput: document.getElementById("allowed-domains-input"),
    outputFormatSelect: document.getElementById("output-format-select"),

    runStatusBadge: document.getElementById("run-status-badge"),
    stopRunBtn: document.getElementById("stop-run-btn"),

    approvalBanner: document.getElementById("approval-banner"),
    approvalRiskLabel: document.getElementById("approval-risk-label"),
    approvalTarget: document.getElementById("approval-target"),
    approvalStep: document.getElementById("approval-step"),
    approvalAction: document.getElementById("approval-action"),
    approvalMetaGrid: document.getElementById("approval-meta-grid"),
    approveActionBtn: document.getElementById("approve-action-btn"),
    editApprovalStepBtn: document.getElementById("edit-approval-step-btn"),
    rejectActionBtn: document.getElementById("reject-action-btn"),

    tabButtons: document.querySelectorAll(".tab-btn"),
    tabPanes: document.querySelectorAll(".tab-pane"),
    tabInkBar: document.getElementById("tab-ink-bar"),
    tabStepsCount: document.getElementById("tab-steps-count"),
    tabResultsBadge: document.getElementById("tab-results-badge"),
    tabAuditCount: document.getElementById("tab-audit-count"),

    workflowEmpty: document.getElementById("workflow-empty"),
    planCard: document.getElementById("plan-card"),
    planTitle: document.getElementById("plan-title"),
    planMeta: document.getElementById("plan-meta"),
    planSafetyNotes: document.getElementById("plan-safety-notes"),
    planReadonlyView: document.getElementById("plan-readonly-view"),
    wfModeDiagramBtn: document.getElementById("wf-mode-diagram-btn"),
    wfModeSpecsBtn: document.getElementById("wf-mode-specs-btn"),
    workflowDiagramPane: document.getElementById("workflow-diagram-pane"),
    workflowDiagramCanvas: document.getElementById("workflow-diagram-canvas"),
    selectedStepInspector: document.getElementById("selected-step-inspector"),
    whyPathCollapse: document.getElementById("why-path-collapse"),
    whyPathCostPill: document.getElementById("why-path-cost-pill"),
    whyPathBody: document.getElementById("why-path-body"),
    workflowSpecsCollapse: document.getElementById("workflow-specs-collapse"),
    planStepsList: document.getElementById("plan-steps-list"),
    planVerificationBox: document.getElementById("plan-verification-box"),

    planEditView: document.getElementById("plan-edit-view"),
    modeVisualBtn: document.getElementById("mode-visual-btn"),
    modeJsonBtn: document.getElementById("mode-json-btn"),
    visualEditorPane: document.getElementById("visual-editor-pane"),
    jsonEditorPane: document.getElementById("json-editor-pane"),
    editWorkflowName: document.getElementById("edit-workflow-name"),
    editDomainsInput: document.getElementById("edit-domains-input"),
    editCompletionCriteria: document.getElementById("edit-completion-criteria"),
    visualStepsContainer: document.getElementById("visual-steps-container"),
    addStepBtn: document.getElementById("add-step-btn"),
    editPlanJson: document.getElementById("edit-plan-json"),
    saveEditBtn: document.getElementById("save-edit-btn"),
    cancelEditBtn: document.getElementById("cancel-edit-btn"),
    editError: document.getElementById("edit-error"),

    editPlanBtn: document.getElementById("edit-plan-btn"),
    approvePlanBtn: document.getElementById("approve-plan-btn"),
    rejectPlanBtn: document.getElementById("reject-plan-btn"),
    runPlanBtn: document.getElementById("run-plan-btn"),

    resultsEmpty: document.getElementById("results-empty"),
    runViewCard: document.getElementById("run-view-card"),
    runProgressText: document.getElementById("run-progress-text"),
    runProgressBar: document.getElementById("run-progress-bar"),
    runErrorBox: document.getElementById("run-error-box"),
    stepResultsList: document.getElementById("step-results-list"),
    finalResultBox: document.getElementById("final-result-box"),
    verificationSummaryBox: document.getElementById("verification-summary-box"),
    finalOutputRendered: document.getElementById("final-output-rendered"),
    finalOutputPre: document.getElementById("final-output-pre"),
    toggleRawBtn: document.getElementById("toggle-raw-btn"),
    copyOutputBtn: document.getElementById("copy-output-btn"),

    auditRunId: document.getElementById("audit-run-id"),
    auditFilter: document.getElementById("audit-filter"),
    verifyAuditBtn: document.getElementById("verify-audit-btn"),
    exportAuditJsonBtn: document.getElementById("export-audit-json-btn"),
    exportAuditCsvBtn: document.getElementById("export-audit-csv-btn"),
    auditVerifyBanner: document.getElementById("audit-verify-banner"),
    auditEventsList: document.getElementById("audit-events-list"),
    refreshAppstateBtn: document.getElementById("refresh-appstate-btn"),
    appstateDiffSummary: document.getElementById("appstate-diff-summary"),
    appstateTablesContainer: document.getElementById("appstate-tables-container"),

    mainTopbar: document.getElementById("main-topbar"),
    headerLiveSignal: document.getElementById("header-live-signal"),
    signalStateLabel: document.getElementById("signal-state-label"),
    rolePill: document.getElementById("role-pill"),
    envPopoverBtn: document.getElementById("env-popover-btn"),
    envPopover: document.getElementById("env-popover"),
    openSettingsEnvBtn: document.getElementById("open-settings-env-btn"),
    accountMenuBtn: document.getElementById("account-menu-btn"),
    accountMenuPopover: document.getElementById("account-menu-popover"),
    disclosureBar: document.getElementById("disclosure-bar"),
    dismissNoticeBtn: document.getElementById("dismiss-notice-btn"),
    openNoticeBtn: document.getElementById("open-notice-btn"),
    openSettingsPill: document.getElementById("open-settings-pill"),
    modelStatusText: document.getElementById("model-status-text"),
    browserStatusText: document.getElementById("browser-status-text"),
    disclosureText: document.getElementById("disclosure-text"),
    studioLogoutBtn: document.getElementById("studio-logout-btn"),
    authTokenInput: document.getElementById("auth-token-input"),
    saveTokenBtn: document.getElementById("save-token-btn"),

    // Settings Drawer
    openSettingsBtn: document.getElementById("open-settings-btn"),
    closeSettingsBtn: document.getElementById("close-settings-btn"),
    settingsBackdrop: document.getElementById("settings-backdrop"),
    settingsDrawer: document.getElementById("settings-drawer"),
    settingsForm: document.getElementById("settings-form"),
    setLlmProvider: document.getElementById("set-llm-provider"),
    setLlmModel: document.getElementById("set-llm-model"),
    setOpenaiBaseUrl: document.getElementById("set-openai-base-url"),
    keyOpenai: document.getElementById("key-openai"),
    keyAnthropic: document.getElementById("key-anthropic"),
    keyGoogle: document.getElementById("key-google"),
    keyGemini: document.getElementById("key-gemini"),
    keyBu: document.getElementById("key-bu"),
    setBrowserMode: document.getElementById("set-browser-mode"),
    setPlannerMode: document.getElementById("set-planner-mode"),
    setBrowserPath: document.getElementById("set-browser-path"),
    setMaxWfSteps: document.getElementById("set-max-wf-steps"),
    setMaxBuSteps: document.getElementById("set-max-bu-steps"),
    setStepTimeout: document.getElementById("set-step-timeout"),
    setRunTimeout: document.getElementById("set-run-timeout"),
    setHeadless: document.getElementById("set-headless"),
    setAutoApproveLowWrite: document.getElementById("set-auto-approve-low-write"),
    setEnableBrowserConnector: document.getElementById("set-enable-browser-connector"),
    setAllowLocalhost: document.getElementById("set-allow-localhost"),
    setTelemetry: document.getElementById("set-telemetry"),
    testReadinessBtn: document.getElementById("test-readiness-btn"),
    saveSettingsBtn: document.getElementById("save-settings-btn"),
    readinessBox: document.getElementById("readiness-box"),
    settingsFeedback: document.getElementById("settings-feedback"),
    srLiveRegion: document.getElementById("sr-live-region"),
    mobileBottomNav: document.getElementById("mobile-bottom-nav"),
    cmdPaletteBackdrop: document.getElementById("cmd-palette-backdrop"),
    cmdPaletteInput: document.getElementById("cmd-palette-input"),
    cmdPaletteList: document.getElementById("cmd-palette-list"),
    toast: document.getElementById("toast"),
  };

  function readCookie(name) {
    const prefix = name + "=";
    for (const part of (document.cookie || "").split(";")) {
      const trimmed = part.trim();
      if (trimmed.startsWith(prefix)) {
        return decodeURIComponent(trimmed.slice(prefix.length));
      }
    }
    return "";
  }

  function authHeaders() {
    const token = localStorage.getItem("workflow_auth_token") || "";
    const headers = { "Content-Type": "application/json" };
    if (token) headers["Authorization"] = "Bearer " + token;
    const csrf = readCookie("bf_csrf");
    if (csrf) headers["X-CSRF-Token"] = csrf;
    return headers;
  }

  async function apiFetch(url, options = {}) {
    const resp = await fetch(url, {
      ...options,
      headers: { ...authHeaders(), ...(options.headers || {}) },
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || `Request failed (${resp.status})`);
    }
    return data;
  }

  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    setTimeout(() => els.toast.classList.add("hidden"), 2800);
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function renderSafeMarkdown(md) {
    const lines = String(md || "").split("\n");
    const out = [];
    let inList = false;
    let i = 0;

    function inlineFormat(s) {
      let safe = escapeHtml(s);
      safe = safe.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
      safe = safe.replace(/`([^`]+)`/g, "<code>$1</code>");
      safe = safe.replace(
        /(https?:\/\/[^\s<]+)/g,
        '<a href="$1" target="_blank" rel="noopener">$1</a>'
      );
      return safe;
    }

    function formatKvValue(key, rawVal) {
      const k = String(key || "").toLowerCase();
      const valStr = typeof rawVal === "string" ? rawVal : JSON.stringify(rawVal);
      if (k === "status") {
        const norm = valStr.toLowerCase();
        const badgeCls = norm === "succeeded" ? "succeeded" : norm === "failed" ? "failed" : "partially_succeeded";
        return `<span class="badge badge-${badgeCls}">${escapeHtml(valStr)}</span>`;
      }
      if ((k.includes("amount") || k.includes("price")) && !Number.isNaN(Number(valStr))) {
        return `<strong class="kv-amount tabular">$${Number(valStr).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong>`;
      }
      if (k.endsWith("_id") || k.includes("code")) {
        return `<code>${escapeHtml(valStr)}</code>`;
      }
      return inlineFormat(valStr);
    }

    function renderKvGrid(entries) {
      return `<div class="kv-grid">${entries
        .map(([k, v]) => {
          const wide = String(v).length > 52 || String(k).toLowerCase().includes("reason") ? " kv-wide" : "";
          const label = k.replace(/_/g, " ").toUpperCase();
          return `<div class="kv-cell${wide}"><span class="kv-label">${escapeHtml(label)}</span><div class="kv-val">${formatKvValue(k, v)}</div></div>`;
        })
        .join("")}</div>`;
    }

    while (i < lines.length) {
      const trimmed = lines[i].trim();
      if (
        trimmed.startsWith("|") &&
        i + 1 < lines.length &&
        lines[i + 1].trim().startsWith("|") &&
        lines[i + 1].includes("---")
      ) {
        if (inList) {
          out.push("</ul>");
          inList = false;
        }
        const headers = trimmed.slice(1, -1).split("|").map((c) => c.trim());
        out.push('<div class="table-scroll"><table><thead><tr>');
        headers.forEach((h) => out.push(`<th>${inlineFormat(h)}</th>`));
        out.push("</tr></thead><tbody>");
        i += 2;
        while (i < lines.length && lines[i].trim().startsWith("|")) {
          const rowCells = lines[i].trim().slice(1, -1).split("|").map((c) => c.trim());
          out.push("<tr>");
          rowCells.forEach((c) => out.push(`<td>${inlineFormat(c)}</td>`));
          out.push("</tr>");
          i++;
        }
        out.push("</tbody></table></div>");
        continue;
      }

      if (trimmed.startsWith("### ")) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<h3>${inlineFormat(trimmed.slice(4))}</h3>`);
      } else if (trimmed.startsWith("## ")) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<h2>${inlineFormat(trimmed.slice(3))}</h2>`);
      } else if (trimmed.startsWith("# ")) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<h1>${inlineFormat(trimmed.slice(2))}</h1>`);
      } else if (trimmed.startsWith("- ") || /^\d+\.\s/.test(trimmed)) {
        // Group consecutive `- key: value` lines into a structured grid
        const kvEntries = [];
        let j = i;
        while (j < lines.length) {
          const t = lines[j].trim();
          const m = t.match(/^-\s+([a-zA-Z0-9_ ]{2,28}):\s+(.+)$/);
          if (!m || m[1].toLowerCase() === "sources") break;
          kvEntries.push([m[1].trim(), m[2].trim()]);
          j++;
        }
        if (kvEntries.length >= 2) {
          if (inList) { out.push("</ul>"); inList = false; }
          out.push(renderKvGrid(kvEntries));
          i = j;
          continue;
        }
        if (!inList) { out.push("<ul>"); inList = true; }
        const itemText = trimmed.startsWith("- ") ? trimmed.slice(2) : trimmed.replace(/^\d+\.\s/, "");
        const srcMatch = itemText.match(/^Sources:\s*(.+)$/i);
        if (srcMatch) {
          const parts = srcMatch[1].split(",").map((s) => s.trim()).filter(Boolean);
          out.push(
            `<li class="source-list-row"><strong>Sources:</strong> <span class="source-chips">${parts
              .map((u) =>
                u.startsWith("http")
                  ? `<a class="source-chip" href="${escapeHtml(u)}" target="_blank" rel="noopener">${escapeHtml(u)}</a>`
                  : `<code class="source-chip">${escapeHtml(u)}</code>`
              )
              .join("")}</span></li>`
          );
        } else {
          out.push(`<li>${inlineFormat(itemText)}</li>`);
        }
      } else if (!trimmed) {
        if (inList) { out.push("</ul>"); inList = false; }
      } else {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<p>${inlineFormat(trimmed)}</p>`);
      }
      i++;
    }
    if (inList) out.push("</ul>");
    return out.join("");
  }

  function renderEvidenceGrid(extractedData) {
    const entries = Object.entries(extractedData || {});
    if (!entries.length) return "";
    return `<div class="kv-grid" style="margin-top:8px;">${entries
      .map(([k, v]) => {
        const valStr = typeof v === "string" ? v : JSON.stringify(v);
        const keyLower = k.toLowerCase();
        const wide = valStr.length > 48 || keyLower.includes("reason") ? " kv-wide" : "";
        let renderedVal = escapeHtml(valStr);
        if (keyLower === "status") {
          const norm = valStr.toLowerCase();
          const cls = norm === "succeeded" ? "succeeded" : norm === "failed" ? "failed" : "partially_succeeded";
          renderedVal = `<span class="badge badge-${cls}">${escapeHtml(valStr)}</span>`;
        } else if ((keyLower.includes("amount") || keyLower.includes("price")) && !Number.isNaN(Number(valStr))) {
          renderedVal = `<strong class="kv-amount tabular">$${Number(valStr).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong>`;
        } else if (keyLower.endsWith("_id") || keyLower.includes("code")) {
          renderedVal = `<code>${escapeHtml(valStr)}</code>`;
        }
        return `<div class="kv-cell${wide}"><span class="kv-label">${escapeHtml(k.replace(/_/g, " "))}</span><div class="kv-val">${renderedVal}</div></div>`;
      })
      .join("")}</div>`;
  }

  function updateTabInkBar() {
    if (!els.tabInkBar) return;
    const activeBtn = document.querySelector(".tab-btn.active");
    if (!activeBtn) return;
    if (window.SpatialMotion && typeof window.SpatialMotion.animateTabPill === "function") {
      window.SpatialMotion.animateTabPill(els.tabInkBar, activeBtn);
    } else {
      els.tabInkBar.style.width = `${activeBtn.offsetWidth}px`;
      els.tabInkBar.style.transform = `translateX(${activeBtn.offsetLeft}px)`;
    }
  }

  async function refreshAppStateTab() {
    if (!els.appstateTablesContainer) return;
    try {
      const state = await apiFetch("/api/demo/state");
      const changedIds = new Set();
      const diffs = [];
      if (currentRun && Array.isArray(currentRun.step_results)) {
        currentRun.step_results.forEach((sr) => {
          (sr.state_diff || []).forEach((d) => {
            if (d.row_id) changedIds.add(String(d.row_id));
            diffs.push(d);
          });
        });
      }
      if (els.appstateDiffSummary) {
        if (diffs.length) {
          els.appstateDiffSummary.classList.remove("hidden");
          els.appstateDiffSummary.innerHTML =
            "<strong>Modified by active run:</strong> " +
            diffs
              .map((d) => {
                const f = d.fields || {};
                const pair = f.status || f._row || Object.values(f)[0] || {};
                return `<code>${escapeHtml(d.row_id)}</code> (${escapeHtml(String(pair.before ?? "none"))} → ${escapeHtml(String(pair.after ?? "updated"))})`;
              })
              .join(", ");
        } else {
          els.appstateDiffSummary.classList.add("hidden");
          els.appstateDiffSummary.innerHTML = "";
        }
      }

      const tableSpecs = [
        ["Payments", state.payments || [], ["payment_id", "customer", "amount_usd", "status", "error_code"]],
        ["Refunds", state.refunds || [], ["refund_id", "payment_id", "amount_usd", "idempotency_key"]],
        ["Customers", state.customers || [], ["customer_id", "name", "tier", "risk_flag"]],
        ["Products", state.products || [], ["product_id", "name", "category", "price_usd", "rating"]],
        ["Orders", state.orders || [], ["order_id", "customer_id", "product_id", "total_usd", "status"]],
        ["Invoices", state.invoices || [], ["invoice_id", "order_id", "amount_usd", "status"]],
        ["Reports", state.reports || [], ["report_id", "billing_month", "title", "created_at"]],
      ];
      els.appstateTablesContainer.innerHTML = tableSpecs
        .map(([title, rows, cols]) => {
          const idKey = cols[0];
          const trs = rows.length
            ? rows
                .map((row) => {
                  const isChanged = changedIds.has(String(row[idKey]));
                  return `<tr class="${isChanged ? "row-changed" : ""}">${cols
                    .map((c) => `<td>${escapeHtml(row[c] ?? "")}</td>`)
                    .join("")}</tr>`;
                })
                .join("")
            : `<tr><td colspan="${cols.length}" class="muted">No records</td></tr>`;
          return `
            <div class="appstate-table-card">
              <h4>${escapeHtml(title)} <span class="badge tabular">${rows.length}</span></h4>
              <table class="appstate-table">
                <thead><tr>${cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
                <tbody>${trs}</tbody>
              </table>
            </div>`;
        })
        .join("");
    } catch (err) {
      els.appstateTablesContainer.innerHTML = `<p class="error-text">${escapeHtml(err.message)}</p>`;
    }
  }

  if (els.refreshAppstateBtn) {
    els.refreshAppstateBtn.addEventListener("click", () => refreshAppStateTab());
  }

  function switchTab(tabName) {
    els.tabButtons.forEach((btn) =>
      btn.classList.toggle("active", btn.getAttribute("data-tab") === tabName)
    );
    els.tabPanes.forEach((pane) =>
      pane.classList.toggle("active", pane.id === `tab-${tabName}`)
    );
    updateTabInkBar();
    if (tabName === "appstate") {
      refreshAppStateTab();
    }
  }

  window.addEventListener("resize", updateTabInkBar);
  requestAnimationFrame(updateTabInkBar);

  function announceStatus(msg) {
    if (!els.srLiveRegion || !msg) return;
    els.srLiveRegion.textContent = msg;
  }

  function syncHeaderTelemetry(run) {
    if (!els.mainTopbar || !els.headerLiveSignal || !els.signalStateLabel) return;
    let state = "idle";
    let label = "Standby";
    if (run && run.status) {
      const announceKey = `${run.run_id}:${run.status}`;
      if (announceKey !== lastAnnouncedRunState) {
        lastAnnouncedRunState = announceKey;
        announceStatus(`Workflow ${run.plan ? run.plan.workflow_name : run.run_id} status is ${run.status.replace("_", " ")}`);
      }
      if (run.status === "running") {
        state = "running";
        label = "Executing Live";
      } else if (run.status === "awaiting_approval") {
        state = "awaiting_approval";
        label = "Approval Gate";
      } else if (run.status === "succeeded") {
        state = "succeeded";
        label = "Verified";
      } else if (run.status === "failed" || run.status === "cancelled") {
        state = "failed";
        label = run.status === "failed" ? "Attention" : "Stopped";
      } else if (run.status === "draft" || run.status === "approved") {
        state = "draft";
        label = run.status === "approved" ? "Approved" : "Plan Ready";
      } else {
        state = run.status;
        label = run.status.replace(/_/g, " ");
      }
    }
    els.mainTopbar.setAttribute("data-run-state", state);
    els.headerLiveSignal.setAttribute("data-state", state);
    els.signalStateLabel.textContent = label;
  }

  els.tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.getAttribute("data-tab")));
  });

  function renderChatMessages(messages) {
    if (!messages || !messages.length) {
      els.chatMessages.innerHTML = "";
      els.chatMessages.appendChild(els.chatWelcome);
      els.chatWelcome.classList.remove("hidden");
      return;
    }
    els.chatWelcome.classList.add("hidden");
    els.chatMessages.innerHTML = messages
      .map((m) => {
        const isProposal =
          m.role === "assistant" &&
          m.metadata &&
          m.metadata.kind === "workflow_proposal" &&
          currentRun &&
          currentRun.run_id === m.run_id &&
          currentRun.status === "draft" &&
          currentRun.plan &&
          !currentRun.plan.needs_clarification;

        const isClarificationWithSites =
          m.role === "assistant" &&
          m.metadata &&
          m.metadata.kind === "clarification_needed" &&
          Array.isArray(m.metadata.suggested_sites) &&
          m.metadata.suggested_sites.length > 0 &&
          currentRun &&
          currentRun.run_id === m.run_id &&
          currentRun.status === "draft" &&
          currentRun.plan &&
          currentRun.plan.needs_clarification;

        const clarOpts =
          m.role === "assistant" &&
          m.metadata &&
          m.metadata.kind === "clarification_needed" &&
          m.metadata.clarification &&
          Array.isArray(m.metadata.clarification.options) &&
          !isClarificationWithSites &&
          currentRun &&
          currentRun.run_id === m.run_id &&
          currentRun.status === "draft" &&
          currentRun.plan &&
          currentRun.plan.needs_clarification
            ? m.metadata.clarification.options
            : [];

        const clarificationChipsHtml = clarOpts.length
          ? `<div class="clarification-chips">
               ${clarOpts
                 .map(
                   (opt) => `
                 <button type="button" class="chip clarification-option-chip" data-value="${escapeHtml(opt.value)}">
                   <strong>${escapeHtml(opt.label)}</strong>
                   ${opt.description ? `<span class="muted"> · ${escapeHtml(opt.description)}</span>` : ""}
                 </button>`
                 )
                 .join("")}
             </div>`
          : "";

        const isResult =
          m.role === "assistant" &&
          m.metadata &&
          m.metadata.kind === "run_result";

        const bodyHtml =
          m.role === "user"
            ? escapeHtml(m.content)
            : `<div class="markdown-body" style="border:none;padding:0;background:transparent;">${renderSafeMarkdown(m.content)}</div>`;

        const sitePickerHtml = isClarificationWithSites
          ? `<div class="site-picker" data-run-id="${escapeHtml(m.run_id)}">
               <div class="site-picker-grid">
                 ${m.metadata.suggested_sites
                   .map(
                     (s) => `
                   <label class="site-option">
                     <input type="checkbox" class="site-pick-cb" value="${escapeHtml(s.domain)}" />
                     <div>
                       <strong>${escapeHtml(s.label)}</strong>
                       <span class="site-domain">${escapeHtml(s.domain)}</span>
                       <span class="site-reason">${escapeHtml(s.reason)}</span>
                     </div>
                   </label>`
                   )
                   .join("")}
               </div>
               <div class="site-picker-footer">
                 <input type="text" class="site-custom-input" placeholder="Or add custom domain(s), e.g. site.com" />
                 <button type="button" class="btn btn-primary btn-small apply-sites-btn">Use Selected Site(s)</button>
               </div>
             </div>`
          : "";

        const actionBar = isProposal
          ? `<div class="msg-actions">
               <button type="button" class="btn btn-primary btn-small chat-approve-run" data-run-id="${escapeHtml(m.run_id)}">Approve &amp; Run</button>
               <button type="button" class="btn btn-secondary btn-small chat-edit-run" data-run-id="${escapeHtml(m.run_id)}">Inspect / Edit Plan</button>
               <button type="button" class="btn btn-danger-outline btn-small chat-reject-run" data-run-id="${escapeHtml(m.run_id)}">Reject</button>
             </div>`
          : isResult
            ? `<div class="msg-actions">
                 <button type="button" class="btn btn-secondary btn-small chat-view-results">Open Results</button>
                 <button type="button" class="btn btn-secondary btn-small chat-view-appstate">Check App State</button>
                 <button type="button" class="btn btn-secondary btn-small chat-view-audit">View Step Audit</button>
                 <button type="button" class="btn btn-small chat-followup-chip" data-followup="Export last month's report">Export report</button>
               </div>`
            : "";

        const kind = m.metadata && m.metadata.kind ? m.metadata.kind : "";
        const kindLabel =
          kind === "workflow_proposal"
            ? "Workflow Plan"
            : kind === "run_result"
              ? "Verified Output"
              : kind === "clarification_needed"
                ? "Select Target"
                : m.role === "assistant"
                  ? "Assistant"
                  : "";
        const tsText = m.created_at ? String(m.created_at).slice(11, 16) : "";

        const headerHtml =
          m.role === "user"
            ? `<div class="msg-meta-row user">
                 ${tsText ? `<span class="msg-time tabular">${escapeHtml(tsText)}</span>` : ""}
                 <span class="msg-author">You</span>
                 <span class="msg-avatar user" aria-hidden="true">U</span>
               </div>`
            : `<div class="msg-meta-row assistant">
                 <span class="msg-avatar assistant" aria-hidden="true">
                   <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/></svg>
                 </span>
                 <span class="msg-author">BrowserFlow AI</span>
                 ${kindLabel ? `<span class="msg-kind-pill">${escapeHtml(kindLabel)}</span>` : ""}
                 ${tsText ? `<span class="msg-time tabular">${escapeHtml(tsText)}</span>` : ""}
               </div>`;

        return `
          <div class="msg-row ${escapeHtml(m.role)}">
            ${headerHtml}
            <div class="msg-bubble">
              ${bodyHtml}
              ${sitePickerHtml}
              ${clarificationChipsHtml}
              ${actionBar}
            </div>
          </div>`;
      })
      .join("");

    els.chatMessages.querySelectorAll(".chat-approve-run").forEach((b) =>
      b.addEventListener("click", async () => {
        const rid = b.getAttribute("data-run-id");
        await approveAndRun(rid);
      })
    );
    els.chatMessages.querySelectorAll(".chat-edit-run").forEach((b) =>
      b.addEventListener("click", () => {
        switchTab("workflow");
        els.editPlanBtn.click();
      })
    );
    els.chatMessages.querySelectorAll(".chat-reject-run").forEach((b) =>
      b.addEventListener("click", async () => {
        await rejectCurrentPlan();
      })
    );
    els.chatMessages.querySelectorAll(".chat-view-results").forEach((b) =>
      b.addEventListener("click", () => switchTab("results"))
    );
    els.chatMessages.querySelectorAll(".chat-view-appstate").forEach((b) =>
      b.addEventListener("click", () => switchTab("appstate"))
    );
    els.chatMessages.querySelectorAll(".chat-view-audit").forEach((b) =>
      b.addEventListener("click", () => switchTab("audit"))
    );
    els.chatMessages.querySelectorAll(".chat-followup-chip").forEach((b) =>
      b.addEventListener("click", () => {
        if (els.chatInput) {
          els.chatInput.value = b.getAttribute("data-followup") || "";
          els.chatInput.focus();
        }
      })
    );

    els.chatMessages.querySelectorAll(".site-pick-cb").forEach((cb) =>
      cb.addEventListener("change", () => {
        cb.closest(".site-option").classList.toggle("selected", cb.checked);
      })
    );

    els.chatMessages.querySelectorAll(".clarification-option-chip").forEach((chip) =>
      chip.addEventListener("click", async () => {
        const val = chip.getAttribute("data-value");
        if (!val || !currentThreadId) return;
        chip.disabled = true;
        try {
          const bundle = await apiFetch(`/api/chat/threads/${currentThreadId}/messages`, {
            method: "POST",
            body: JSON.stringify({ message: val }),
          });
          applyThreadBundle(bundle);
          await refreshThreads();
          await refreshHistory();
        } catch (err) {
          els.chatError.textContent = err.message;
        } finally {
          chip.disabled = false;
        }
      })
    );

    els.chatMessages.querySelectorAll(".apply-sites-btn").forEach((btn) =>
      btn.addEventListener("click", async () => {
        const picker = btn.closest(".site-picker");
        const checked = Array.from(picker.querySelectorAll(".site-pick-cb:checked")).map(
          (c) => c.value
        );
        const customRaw = (picker.querySelector(".site-custom-input").value || "").trim();
        const customList = customRaw
          ? customRaw
              .split(/[\s,;]+/)
              .map((s) => s.trim())
              .filter(Boolean)
          : [];
        const selected = Array.from(new Set([...checked, ...customList]));
        if (!selected.length) {
          showToast("Select at least one site or enter a custom domain.");
          return;
        }
        btn.disabled = true;
        try {
          const bundle = await apiFetch(`/api/chat/threads/${currentThreadId}/messages`, {
            method: "POST",
            body: JSON.stringify({
              message: `Use selected reference site(s): ${selected.join(", ")}`,
              allowed_domains: selected,
              output_format: els.outputFormatSelect.value,
            }),
          });
          applyThreadBundle(bundle);
          await refreshThreads();
          await refreshHistory();
        } catch (err) {
          els.chatError.textContent = err.message;
        } finally {
          btn.disabled = false;
        }
      })
    );

    els.chatMessages.scrollTop = els.chatMessages.scrollHeight;
  }

  function renderPathExplanation(plan) {
    if (!els.whyPathCollapse || !els.whyPathBody) return;
    const expl = plan && plan.explanation;
    if (!expl || !(expl.chosen_path || []).length) {
      els.whyPathCollapse.classList.add("hidden");
      els.whyPathBody.innerHTML = "";
      return;
    }
    els.whyPathCollapse.classList.remove("hidden");
    if (els.whyPathCostPill) {
      els.whyPathCostPill.textContent = `Total cost: ${expl.total_cost}`;
    }
    const chosenChips = (expl.chosen_path || [])
      .map((a) => `<span class="why-chip">${escapeHtml(a)}</span>`)
      .join('<span class="muted">→</span>');
    const reasonsHtml = (expl.step_reasons || [])
      .map((r) => `<li><code>${escapeHtml(r.action)}</code> — ${escapeHtml(r.reason)}</li>`)
      .join("");
    const skippedHtml = (expl.skipped_steps || []).length
      ? `<div class="why-sub"><strong>Steps skipped (already known):</strong><ul>${expl.skipped_steps
          .map((s) => `<li><code>${escapeHtml(s.action)}</code> — ${escapeHtml(s.reason)}</li>`)
          .join("")}</ul></div>`
      : "";
    const altsHtml = (expl.alternatives || []).length
      ? `<div class="why-sub"><strong>Alternative paths compared:</strong><ul>${expl.alternatives
          .map(
            (alt) =>
              `<li><code>${escapeHtml((alt.actions || []).join(" → "))}</code> <span class="badge tabular">cost ${Number(alt.total_cost || 0)}</span> <span class="muted">${escapeHtml(alt.reason || "")}</span></li>`
          )
          .join("")}</ul></div>`
      : "";
    els.whyPathBody.innerHTML = `
      <div class="why-chosen-row"><strong>Optimal path:</strong> ${chosenChips}</div>
      ${reasonsHtml ? `<div class="why-sub"><strong>Per-step rationale:</strong><ul>${reasonsHtml}</ul></div>` : ""}
      ${skippedHtml}
      ${altsHtml}`;
  }

  function renderPermissionPill(step) {
    const p = (step && step.permission) || "allowed";
    if (p === "blocked") {
      const lbl = (step.permission_reason || "").toLowerCase().includes("owner")
        ? "Requires Owner"
        : "Permission Denied";
      return `<span class="badge badge-blocked" title="${escapeHtml(step.permission_reason || "")}">${lbl}</span>`;
    }
    if (p === "needs_approval" || step.requires_approval) {
      return `<span class="approval-tag" title="${escapeHtml(step.permission_reason || "")}">Needs Approval</span>`;
    }
    return `<span class="badge badge-allowed" title="${escapeHtml(step.permission_reason || "")}">Allowed</span>`;
  }

  function renderSelectedStepBox(step, idx, status) {
    if (!els.selectedStepInspector || !step) return;
    els.selectedStepInspector.classList.remove("hidden");
    const statusBadge =
      status !== "pending"
        ? `<span class="badge badge-${status}">${escapeHtml(status.replace("_", " "))}</span>`
        : "";
    els.selectedStepInspector.innerHTML = `
      <div class="step-top">
        <strong>Selected Node · Step ${idx + 1}: ${escapeHtml(step.title)}</strong>
        <span class="btn-group">${renderPermissionPill(step)} ${statusBadge}</span>
      </div>
      ${step.permission_reason ? `<div class="step-meta"><strong>Permission:</strong> ${escapeHtml(step.permission_reason)}</div>` : ""}
      <div class="step-meta"><strong>Purpose:</strong> ${escapeHtml(step.purpose)}</div>
      <div class="step-meta"><strong>Goal:</strong> ${escapeHtml(step.browser_goal)}</div>
      ${step.target_url ? `<div class="step-meta"><strong>Target URL:</strong> <code>${escapeHtml(step.target_url)}</code></div>` : ""}
      <div class="step-meta"><strong>Expected Result:</strong> ${escapeHtml(step.expected_result)}</div>`;
  }

  function renderWorkflowFlowchart(run, plan, stepResultMap) {
    if (!els.workflowDiagramCanvas) return;
    const steps = plan.steps || [];
    if (!selectedStepId || !steps.some((s) => s.id === selectedStepId)) {
      selectedStepId = steps.length ? steps[0].id : null;
    }

    const strategyText = (plan.planning_strategy || "browser_workflow").replace(/_/g, " ");
    const domainScope = plan.allowed_domains.length
      ? plan.allowed_domains.join(", ")
      : "Internal App Action Graph";

    function fcArrowSvg(active, done, hasGate) {
      const cls = active ? " is-active" : done ? " is-done" : "";
      const gateChip = hasGate
        ? `<span class="fc-gate-diamond"><svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/></svg> Approval Gate</span>`
        : "";
      return `
        <div class="fc-edge-wrap${cls}">
          <svg class="fc-edge-svg" viewBox="0 0 40 36" aria-hidden="true">
            <path class="fc-edge-line fc-edge-path" d="M 20 0 C 20 12, 20 18, 20 28" />
            <path class="fc-edge-dash fc-edge-path-flow" d="M 20 0 C 20 12, 20 18, 20 28" />
            <polygon class="fc-edge-arrow" points="15,24 25,24 20,34" />
          </svg>
          ${gateChip}
        </div>`;
    }

    const triggerHtml = `
      <div class="fc-node fc-node-start">
        <div class="fc-node-top">
          <span class="fc-kind-chip">Intent Trigger</span>
          <span class="mono">${escapeHtml(strategyText)}</span>
        </div>
        <div class="fc-node-title">${escapeHtml(plan.workflow_name)}</div>
        <div class="fc-node-sub">Scope: <code>${escapeHtml(domainScope)}</code></div>
      </div>`;

    const nodesHtml = steps
      .map((step, idx) => {
        const sr = stepResultMap[step.id];
        const status = sr ? sr.status : "pending";
        const isSelected = step.id === selectedStepId ? " is-selected" : "";
        const catLabel = step.action_name
          ? `action: ${step.action_name}`
          : step.action_category || "browser";
        const edgeHtml = fcArrowSvg(status === "running", status === "succeeded", step.requires_approval);
        return `${edgeHtml}
          <button type="button" class="fc-node fc-node-step status-${status}${isSelected}" data-fc-step-id="${escapeHtml(step.id)}" style="--stagger-i: ${Math.min(idx, 8)};">
            <div class="fc-node-top">
              <span class="fc-step-index tabular">Step ${idx + 1}</span>
              <span class="mono">${escapeHtml(catLabel)}</span>
              ${renderPermissionPill(step)}
              ${status !== "pending" ? `<span class="badge badge-${status}">${escapeHtml(status.replace("_", " "))}</span>` : ""}
            </div>
            <div class="fc-node-title">${escapeHtml(step.title)}</div>
            <div class="fc-node-sub">${escapeHtml(step.permission === "blocked" && step.permission_reason ? step.permission_reason : step.purpose)}</div>
          </button>`;
      })
      .join("");

    const endDone = run.status === "succeeded";
    const endFail = run.status === "failed" || run.status === "cancelled";
    const terminalCls = endDone ? " status-succeeded" : endFail ? " status-failed" : "";
    const endHtml = `${fcArrowSvg(run.status === "running", endDone, false)}
      <div class="fc-node fc-node-end${terminalCls}">
        <div class="fc-node-top">
          <span class="fc-kind-chip">Verification Gate</span>
          <span class="badge badge-${run.status}">${escapeHtml(run.status.replace("_", " "))}</span>
        </div>
        <div class="fc-node-title">Verified Output &amp; Audit Ledger</div>
        <div class="fc-node-sub">${escapeHtml(plan.verification.completion_criteria)}</div>
      </div>`;

    els.workflowDiagramCanvas.innerHTML = `<div class="fc-flow">${triggerHtml}${nodesHtml}${endHtml}</div>`;
    const runKey = `${run.run_id}:${steps.length}:${plan.workflow_name}`;
    if (runKey !== lastCascadedRunKey) {
      lastCascadedRunKey = runKey;
      if (window.SpatialMotion && typeof window.SpatialMotion.cascadeWorkflowNodes === "function") {
        window.SpatialMotion.cascadeWorkflowNodes(els.workflowDiagramCanvas);
      }
    }

    const selIdx = steps.findIndex((s) => s.id === selectedStepId);
    if (selIdx >= 0) {
      const selStep = steps[selIdx];
      const selSr = stepResultMap[selStep.id];
      renderSelectedStepBox(selStep, selIdx, selSr ? selSr.status : "pending");
    } else if (els.selectedStepInspector) {
      els.selectedStepInspector.classList.add("hidden");
    }

    els.workflowDiagramCanvas.querySelectorAll("[data-fc-step-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedStepId = btn.getAttribute("data-fc-step-id");
        renderWorkflowFlowchart(run, plan, stepResultMap);
      });
    });
  }

  function applyWorkflowViewMode(mode) {
    workflowViewMode = mode;
    if (els.wfModeDiagramBtn) els.wfModeDiagramBtn.classList.toggle("active", mode === "diagram");
    if (els.wfModeSpecsBtn) els.wfModeSpecsBtn.classList.toggle("active", mode === "specs");
    if (els.workflowDiagramPane) els.workflowDiagramPane.classList.toggle("hidden", mode !== "diagram");
    if (els.workflowSpecsCollapse) {
      els.workflowSpecsCollapse.open = mode === "specs";
    }
  }

  if (els.wfModeDiagramBtn && els.wfModeSpecsBtn) {
    els.wfModeDiagramBtn.addEventListener("click", () => applyWorkflowViewMode("diagram"));
    els.wfModeSpecsBtn.addEventListener("click", () => applyWorkflowViewMode("specs"));
  }

  function renderRun(run, auditEvents) {
    currentRun = run;
    if (auditEvents) currentAuditEvents = auditEvents;
    syncHeaderTelemetry(run);

    if (!run || !run.plan) {
      els.runStatusBadge.classList.add("hidden");
      els.stopRunBtn.classList.add("hidden");
      els.workflowEmpty.classList.remove("hidden");
      els.planCard.classList.add("hidden");
      els.resultsEmpty.classList.remove("hidden");
      els.runViewCard.classList.add("hidden");
      els.approvalBanner.classList.add("hidden");
      els.tabStepsCount.textContent = "0";
      els.tabResultsBadge.textContent = "0";
      renderAudit(null, []);
      return;
    }

    const plan = run.plan;
    els.runStatusBadge.textContent = run.status.replace("_", " ");
    els.runStatusBadge.className = `badge badge-${run.status}`;
    els.runStatusBadge.classList.remove("hidden");

    els.workflowEmpty.classList.add("hidden");
    els.planCard.classList.remove("hidden");
    els.planTitle.textContent = plan.workflow_name;
    const strategyLabel = (plan.planning_strategy || "browser_workflow").replace(/_/g, " ");
    const domainLabel = plan.allowed_domains.length
      ? `Domains: ${plan.allowed_domains.join(", ")}`
      : "Target: Internal App Actions";
    els.planMeta.textContent =
      `Run ${run.run_id} · Strategy: ${strategyLabel} · ${domainLabel} · Format: ${plan.output_format}`;

    els.tabStepsCount.textContent = String((plan.steps || []).length);

    if (plan.safety_notes && plan.safety_notes.length) {
      els.planSafetyNotes.classList.remove("hidden");
      els.planSafetyNotes.innerHTML =
        "<strong>Policy:</strong> " + plan.safety_notes.map(escapeHtml).join(" ");
    } else {
      els.planSafetyNotes.classList.add("hidden");
    }

    const stepResultMap = {};
    (run.step_results || []).forEach((sr) => {
      stepResultMap[sr.step_id] = sr;
    });

    els.planStepsList.innerHTML = (plan.steps || [])
      .map((step, idx) => {
        const sr = stepResultMap[step.id];
        const status = sr ? sr.status : "pending";
        const statusBadge =
          status !== "pending"
            ? `<span class="badge badge-${status}">${escapeHtml(status.replace("_", " "))}</span>`
            : `<span class="badge">${escapeHtml(step.action_category)}</span>`;
        const connCls = status === "running" ? " active" : status === "succeeded" ? " completed" : "";
        const connector = idx < plan.steps.length - 1 ? `<div class="pipeline-connector${connCls}"></div>` : "";
        return `
          <div class="pipeline-node status-${status}" style="--stagger-i: ${Math.min(idx, 8)};">
            <div class="step-top">
              <strong><span class="tabular">${idx + 1}.</span> ${escapeHtml(step.title)}</strong>
              <span class="btn-group">${renderPermissionPill(step)} ${statusBadge}</span>
            </div>
            ${step.permission_reason ? `<div class="step-meta"><strong>Permission:</strong> ${escapeHtml(step.permission_reason)}</div>` : ""}
            <div class="step-meta">${escapeHtml(step.purpose)}</div>
            <div class="step-meta"><strong>Goal:</strong> ${escapeHtml(step.browser_goal)}</div>
            ${step.target_url ? `<div class="step-meta"><strong>URL:</strong> <code>${escapeHtml(step.target_url)}</code></div>` : ""}
            <div class="step-meta"><strong>Expected:</strong> ${escapeHtml(step.expected_result)}</div>
          </div>${connector}`;
      })
      .join("");

    els.planVerificationBox.innerHTML =
      `<strong>Verification:</strong> ${escapeHtml(plan.verification.completion_criteria)}` +
      (plan.verification.require_source_urls ? " · <em>Allowed source URLs required</em>" : "");

    renderPathExplanation(plan);
    renderWorkflowFlowchart(run, plan, stepResultMap);
    applyWorkflowViewMode(workflowViewMode);

    const isActive = run.status === "running" || run.status === "awaiting_approval";
    const isTerminal = ["succeeded", "partially_succeeded", "failed", "cancelled"].includes(run.status);

    const hasBlockedStep = (plan.steps || []).some((s) => s.permission === "blocked");
    els.editPlanBtn.disabled = isActive || isTerminal;
    els.approvePlanBtn.disabled = isActive || isTerminal || plan.needs_clarification || hasBlockedStep;
    els.rejectPlanBtn.disabled = isActive || isTerminal;
    els.runPlanBtn.disabled = isActive || plan.needs_clarification || hasBlockedStep;
    els.stopRunBtn.classList.toggle("hidden", !isActive);

    if (run.pending_approval && run.status === "awaiting_approval") {
      const pa = run.pending_approval;
      els.approvalBanner.classList.remove("hidden");
      els.approvalTarget.textContent = pa.target_site;
      els.approvalStep.textContent = pa.step_id;
      els.approvalAction.textContent = pa.proposed_action;
      if (els.approvalRiskLabel) {
        const tierTxt = String(pa.risk_level || "consequential").replace("_", " ").toUpperCase();
        els.approvalRiskLabel.textContent = `${tierTxt} · Approval Required`;
      }
      if (els.approveActionBtn) {
        const isConsequential = String(pa.risk_level || "consequential").toLowerCase() === "consequential";
        els.approveActionBtn.dataset.requiresHold = isConsequential ? "true" : "false";
        const holdLabel = els.approveActionBtn.querySelector(".hold-label");
        const btnText = isConsequential ? "Hold 0.8s to Approve" : "Approve This Action";
        if (holdLabel) {
          holdLabel.textContent = btnText;
        } else {
          els.approveActionBtn.textContent = btnText;
        }
        bindSpatialMotionHooks();
      }
      if (els.approvalMetaGrid) {
        const preview = pa.before_after_preview || {};
        const previewTxt =
          preview.before !== undefined && preview.after !== undefined
            ? `${preview.before} → ${preview.after}`
            : "State mutation";
        els.approvalMetaGrid.innerHTML = `
          <div><span>Target Record</span><strong>${escapeHtml(pa.target_record || pa.target_site)}</strong></div>
          <div><span>Before → After</span><strong>${escapeHtml(previewTxt)}</strong></div>
          ${pa.amount_usd !== null && pa.amount_usd !== undefined ? `<div><span>Amount</span><strong class="tabular">$${Number(pa.amount_usd).toFixed(2)}</strong></div>` : ""}
          <div><span>Reversible</span><strong>${pa.reversible === false ? "No (writes ledger record)" : "Yes"}</strong></div>
          <div><span>Acting Role</span><strong>${escapeHtml(pa.acting_role || "owner")}</strong></div>`;
      }
    } else {
      els.approvalBanner.classList.add("hidden");
    }

    const hasExecution =
      run.status !== "draft" ||
      (run.step_results || []).some((s) => s.status !== "pending") ||
      Boolean(run.final_output) ||
      Boolean(run.error);

    els.resultsEmpty.classList.toggle("hidden", hasExecution);
    els.runViewCard.classList.toggle("hidden", !hasExecution);

    if (hasExecution) {
      const total = (run.step_results || []).length;
      const doneCount = (run.step_results || []).filter((s) =>
        ["succeeded", "partially_succeeded", "failed", "cancelled", "skipped"].includes(s.status)
      ).length;
      els.tabResultsBadge.textContent = `${doneCount}/${total}`;
      const pct = total > 0 ? Math.round((doneCount / total) * 100) : 0;
      els.runProgressBar.style.width = `${pct}%`;
      els.runProgressBar.classList.toggle("is-active", run.status === "running");
      els.runProgressText.textContent =
        `${doneCount}/${total} steps` +
        (run.browser_session_id ? ` · Session ${run.browser_session_id}` : "");

      if (run.error) {
        els.runErrorBox.classList.remove("hidden");
        els.runErrorBox.textContent = run.error;
      } else {
        els.runErrorBox.classList.add("hidden");
      }

      els.stepResultsList.innerHTML = (run.step_results || [])
        .map((sr, idx) => {
          const urlsHtml = (sr.source_urls || []).length
            ? `<div class="step-meta" style="margin-top:8px;"><strong>Sources:</strong> <span class="source-chips">${(sr.source_urls || [])
                .map((u) =>
                  u.startsWith("http")
                    ? `<a class="source-chip" href="${escapeHtml(u)}" target="_blank" rel="noopener">${escapeHtml(u)}</a>`
                    : `<code class="source-chip">${escapeHtml(u)}</code>`
                )
                .join("")}</span></div>`
            : "";
          const evGrid = renderEvidenceGrid(sr.extracted_data);
          const diffHtml =
            sr.state_diff && sr.state_diff.length
              ? `<div class="state-diff-strip">
                   <strong>Verified DB State Diff:</strong>
                   ${sr.state_diff
                     .map((d) => {
                       const f = d.fields || {};
                       const firstKey = f.status ? "status" : f._row ? "_row" : Object.keys(f)[0];
                       const pair = firstKey ? f[firstKey] : {};
                       const beforeVal = pair.before ?? "none";
                       const afterVal = pair.after ?? "updated";
                       return `<span class="diff-pill"><code>${escapeHtml(d.table)} ${escapeHtml(d.row_id)}</code>${firstKey && firstKey !== "_row" ? ` (${escapeHtml(firstKey)})` : ""}: ${escapeHtml(String(beforeVal))} → <strong>${escapeHtml(String(afterVal))}</strong></span>`;
                     })
                     .join(" ")}
                 </div>`
              : "";
          const failureCardHtml =
            sr.status === "failed"
              ? `<div class="failure-recovery-card" data-step-id="${escapeHtml(sr.step_id)}">
                   <div class="step-meta"><strong>Recovery options:</strong> Choose how to recover this failed step.</div>
                   <div class="btn-group" style="margin-top:6px;">
                     <button type="button" class="btn btn-primary btn-small sr-retry-btn" data-step-id="${escapeHtml(sr.step_id)}">Retry</button>
                     <button type="button" class="btn btn-secondary btn-small sr-alt-btn" data-step-id="${escapeHtml(sr.step_id)}">Use alternative path</button>
                     <button type="button" class="btn btn-small sr-edit-btn">Edit step</button>
                     <button type="button" class="btn btn-small sr-ask-btn" data-step-id="${escapeHtml(sr.step_id)}">Ask me</button>
                   </div>
                 </div>`
              : "";
          return `
            <div class="step-item" style="--stagger-i: ${Math.min(idx, 8)};">
              <div class="step-top">
                <strong>${escapeHtml(sr.step_title || sr.step_id)}${sr.retry_count ? ` <span class="badge" title="Retried ×${Number(sr.retry_count)}">Retried automatically</span>` : ""}${sr.recovered_from_step_id ? ` <span class="approval-tag">Auto-Recovered from ${escapeHtml(sr.recovered_from_step_id)}</span>` : ""}</strong>
                <span class="badge badge-${sr.status}">${escapeHtml(sr.status.replace("_", " "))}</span>
              </div>
              ${sr.summary ? `<div class="step-summary-banner">${escapeHtml(sr.summary)}</div>` : ""}
              ${diffHtml}
              ${evGrid}
              ${urlsHtml}
              ${sr.missing_fields && sr.missing_fields.length ? `<div class="step-meta"><strong>Missing:</strong> ${escapeHtml(sr.missing_fields.join(", "))}</div>` : ""}
              ${sr.uncertainties && sr.uncertainties.length ? `<div class="step-meta"><strong>Uncertainties:</strong> ${escapeHtml(sr.uncertainties.join("; "))}</div>` : ""}
              ${sr.verification_notes && sr.verification_notes.length ? `<div class="step-meta"><strong>Verification:</strong> ${escapeHtml(sr.verification_notes.join(" | "))}</div>` : ""}
              ${sr.error ? `<div class="error-text">${escapeHtml(sr.error)}</div>` : ""}
              ${failureCardHtml}
            </div>`;
        })
        .join("");

      els.stepResultsList.querySelectorAll(".sr-retry-btn").forEach((btn) =>
        btn.addEventListener("click", async () => {
          if (!currentRun) return;
          btn.disabled = true;
          try {
            const d = await apiFetch(
              `/api/runs/${currentRun.run_id}/steps/${btn.getAttribute("data-step-id")}/retry`,
              { method: "POST" }
            );
            renderRun(d.run, d.audit_events);
          } catch (err) {
            showToast(err.message);
          } finally {
            btn.disabled = false;
          }
        })
      );
      els.stepResultsList.querySelectorAll(".sr-alt-btn").forEach((btn) =>
        btn.addEventListener("click", async () => {
          if (!currentRun) return;
          btn.disabled = true;
          try {
            const d = await apiFetch(
              `/api/runs/${currentRun.run_id}/steps/${btn.getAttribute("data-step-id")}/alternate`,
              { method: "POST" }
            );
            renderRun(d.run, d.audit_events);
          } catch (err) {
            showToast(err.message);
          } finally {
            btn.disabled = false;
          }
        })
      );
      els.stepResultsList.querySelectorAll(".sr-edit-btn").forEach((btn) =>
        btn.addEventListener("click", () => {
          switchTab("workflow");
          if (els.editPlanBtn) els.editPlanBtn.click();
        })
      );
      els.stepResultsList.querySelectorAll(".sr-ask-btn").forEach((btn) =>
        btn.addEventListener("click", () => {
          const sid = btn.getAttribute("data-step-id");
          if (els.chatInput) {
            els.chatInput.value = `Step ${sid} failed — how should I modify or recover it? `;
            els.chatInput.focus();
          }
        })
      );

      if (run.final_output) {
        els.finalResultBox.classList.remove("hidden");
        const vs = run.verification_summary || {};
        els.verificationSummaryBox.innerHTML =
          `<strong>Verification:</strong> ${vs.overall_passed ? "Passed" : "Partial / Unverified"} ` +
          `(${vs.steps_succeeded || 0}/${vs.steps_total || 0} steps verified)`;
        els.finalOutputPre.textContent = run.final_output;
        els.finalOutputRendered.innerHTML = renderSafeMarkdown(run.final_output);
        els.finalOutputPre.classList.toggle("hidden", !showRawOutput);
        els.finalOutputRendered.classList.toggle("hidden", showRawOutput);
      } else {
        els.finalResultBox.classList.add("hidden");
      }
    } else {
      els.tabResultsBadge.textContent = "0";
    }

    renderAudit(run.run_id, currentAuditEvents);

    if (document.getElementById("tab-appstate")?.classList.contains("active")) {
      refreshAppStateTab();
    }

    if (isActive) {
      startPolling(run.run_id);
    } else {
      stopPolling();
    }
  }

  function renderAudit(runId, events) {
    const evList = events || [];
    const prevCount = lastAuditCount;
    els.tabAuditCount.textContent = String(evList.length);
    if (evList.length > prevCount && prevCount > 0 && window.SpatialMotion?.bounceBadge) {
      window.SpatialMotion.bounceBadge(els.tabAuditCount);
    }
    lastAuditCount = evList.length;
    els.auditRunId.textContent = runId ? `Run ${runId}` : "No run selected.";
    const filterVal = els.auditFilter.value || "all";
    const filtered = evList.filter((ev) => {
      if (filterVal === "steps") return ev.event_type.startsWith("step_") || ev.event_type.startsWith("run_");
      if (filterVal === "approvals") return ev.event_type.includes("approval") || ev.event_type.includes("plan_") || ev.event_type.includes("policy");
      return true;
    });

    if (!filtered.length) {
      els.auditEventsList.innerHTML = '<p class="muted">No matching audit events.</p>';
      return;
    }

    const highlightNewest = evList.length > prevCount && prevCount > 0;
    els.auditEventsList.innerHTML = filtered
      .map((ev, idx) => {
        let cls = "";
        if (ev.event_type.includes("approval")) cls = "event-approval";
        else if (ev.event_type === "run_finished") cls = "event-finish";
        else if (ev.event_type.includes("cancel") || ev.event_type.includes("block")) cls = "event-error";
        const isFreshHash = highlightNewest && idx === filtered.length - 1 ? " is-new-hash" : "";
        const hasDetails = ev.details && Object.keys(ev.details).length > 0;
        return `
          <div class="audit-item ${cls}${isFreshHash}" style="--stagger-i: ${Math.min(idx, 10)};">
            <div class="step-top">
              <strong>${escapeHtml(ev.event_type)}</strong>
              <span class="muted">${escapeHtml(ev.actor)} (${escapeHtml(ev.role)})</span>
            </div>
            <div>${escapeHtml(ev.message)}</div>
            <div class="muted tabular">${escapeHtml(ev.timestamp)}${ev.step_id ? ` · step: ${escapeHtml(ev.step_id)}` : ""}${ev.latency_ms !== null && ev.latency_ms !== undefined ? ` · ${Number(ev.latency_ms)} ms` : ""}${ev.event_hash ? ` · hash:${escapeHtml(String(ev.event_hash).slice(0, 10))}` : ""}</div>
            ${hasDetails ? `<pre class="audit-details">${escapeHtml(JSON.stringify(ev.details, null, 2))}</pre>` : ""}
          </div>`;
      })
      .join("");
  }

  els.auditFilter.addEventListener("change", () => {
    renderAudit(currentRun ? currentRun.run_id : null, currentAuditEvents);
  });

  if (els.verifyAuditBtn) {
    els.verifyAuditBtn.addEventListener("click", async () => {
      els.verifyAuditBtn.disabled = true;
      try {
        const q = currentRun ? `?run_id=${encodeURIComponent(currentRun.run_id)}` : "";
        const res = await apiFetch(`/api/audit/verify${q}`);
        if (els.auditVerifyBanner) {
          els.auditVerifyBanner.className = res.valid ? "alert alert-ok" : "alert alert-error";
          els.auditVerifyBanner.textContent = res.reason || (res.valid ? "Verified intact" : "Tamper detected");
          els.auditVerifyBanner.classList.remove("hidden");
        }
      } catch (err) {
        showToast(err.message);
      } finally {
        els.verifyAuditBtn.disabled = false;
      }
    });
  }

  function downloadAuditExport(fmt) {
    if (!currentRun) {
      showToast("Select a run first to export its audit log.");
      return;
    }
    window.open(`/api/runs/${encodeURIComponent(currentRun.run_id)}/audit/export?format=${fmt}`, "_blank");
  }
  if (els.exportAuditJsonBtn) {
    els.exportAuditJsonBtn.addEventListener("click", () => downloadAuditExport("json"));
  }
  if (els.exportAuditCsvBtn) {
    els.exportAuditCsvBtn.addEventListener("click", () => downloadAuditExport("csv"));
  }

  function formatDateTimeShort(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16).replace("T", " ");
    const datePart = d.toLocaleDateString(undefined, { month: "short", day: "2-digit" });
    const timePart = d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false });
    return `${datePart} · ${timePart}`;
  }

  function renderThreadsList() {
    if (!allThreads.length) {
      els.threadsList.innerHTML = '<p class="muted">No conversations yet.</p>';
      return;
    }
    els.threadsList.innerHTML = allThreads
      .map(
        (t) => `
        <div class="rail-item ${currentThreadId === t.thread_id ? "active" : ""}" data-thread-id="${escapeHtml(t.thread_id)}">
          <div class="rail-item-title">${escapeHtml(t.title)}</div>
          <div class="rail-item-sub"><span>${escapeHtml(formatDateTimeShort(t.updated_at))}</span></div>
        </div>`
      )
      .join("");
    els.threadsList.querySelectorAll(".rail-item").forEach((el) => {
      el.addEventListener("click", () => loadThread(el.getAttribute("data-thread-id")));
    });
  }

  function renderHistoryList() {
    const query = (els.historySearch.value || "").trim().toLowerCase();
    const statusFilter = els.runsStatusFilter ? els.runsStatusFilter.value : "all";
    const filtered = allRuns.filter((r) => {
      if (statusFilter !== "all") {
        if (statusFilter === "failed" && !["failed", "cancelled"].includes(r.status)) return false;
        if (statusFilter !== "failed" && r.status !== statusFilter) return false;
      }
      if (!query) return true;
      return (
        r.prompt.toLowerCase().includes(query) ||
        r.status.toLowerCase().includes(query) ||
        ((r.plan && r.plan.workflow_name) || "").toLowerCase().includes(query)
      );
    });

    if (!filtered.length) {
      els.runsHistoryList.innerHTML = '<p class="muted">No matching runs.</p>';
      return;
    }
    els.runsHistoryList.innerHTML = filtered
      .map(
        (r) => `
        <div class="rail-item ${currentRun && currentRun.run_id === r.run_id ? "active" : ""}" data-run-id="${escapeHtml(r.run_id)}">
          <div class="rail-item-title">${escapeHtml((r.plan && r.plan.workflow_name) || r.run_id)}</div>
          <div class="rail-item-sub">
            <span class="badge badge-${r.status}">${escapeHtml(r.status.replace("_", " "))}</span>
            <span>${escapeHtml(formatDateTimeShort(r.created_at))}</span>
          </div>
        </div>`
      )
      .join("");

    els.runsHistoryList.querySelectorAll(".rail-item").forEach((el) => {
      el.addEventListener("click", async () => {
        const rid = el.getAttribute("data-run-id");
        const detail = await apiFetch(`/api/runs/${rid}?record_view=true`);
        renderRun(detail.run, detail.audit_events);
        renderHistoryList();
      });
    });
  }

  async function refreshThreads() {
    try {
      const data = await apiFetch("/api/chat/threads");
      allThreads = data.threads || [];
      renderThreadsList();
    } catch (err) {
      console.error(err);
    }
  }

  async function refreshHistory() {
    try {
      const data = await apiFetch("/api/runs");
      allRuns = data.runs || [];
      renderHistoryList();
    } catch (err) {
      console.error(err);
    }
  }

  async function loadThread(threadId) {
    const bundle = await apiFetch(`/api/chat/threads/${threadId}`);
    applyThreadBundle(bundle);
  }

  function applyThreadBundle(bundle) {
    const thread = bundle.thread;
    currentThreadId = thread.thread_id;
    els.chatThreadTitle.textContent = thread.title;
    els.chatThreadMeta.textContent = `Thread ${thread.thread_id} · Created by ${thread.created_by}`;
    currentAuditEvents = bundle.audit_events || [];
    renderRun(bundle.active_run, currentAuditEvents);
    renderChatMessages(bundle.messages || []);
    renderThreadsList();
    renderHistoryList();
  }

  function startPolling(runId) {
    if (pollTimer) return;
    pollTimer = setInterval(async () => {
      try {
        if (currentThreadId) {
          const bundle = await apiFetch(`/api/chat/threads/${currentThreadId}`);
          applyThreadBundle(bundle);
          if (bundle.active_run && !["running", "awaiting_approval"].includes(bundle.active_run.status)) {
            stopPolling();
            refreshHistory();
            refreshThreads();
            refreshStarters();
          }
        } else {
          const detail = await apiFetch(`/api/runs/${runId}`);
          renderRun(detail.run, detail.audit_events);
          if (!["running", "awaiting_approval"].includes(detail.run.status)) {
            stopPolling();
            refreshHistory();
            refreshStarters();
          }
        }
      } catch (_err) {
        stopPolling();
      }
    }, 850);
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  async function approveAndRun(runId) {
    const targetId = runId || (currentRun && currentRun.run_id);
    if (!targetId) return;
    try {
      await apiFetch(`/api/runs/${targetId}/approve-plan`, { method: "POST" });
      const data = await apiFetch(`/api/runs/${targetId}/start`, { method: "POST" });
      renderRun(data.run, data.audit_events);
      if (currentThreadId) {
        await loadThread(currentThreadId);
      }
      switchTab("results");
      refreshHistory();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function rejectCurrentPlan() {
    if (!currentRun) return;
    const data = await apiFetch(`/api/runs/${currentRun.run_id}/reject-plan`, {
      method: "POST",
      body: JSON.stringify({ reason: "Rejected by user before execution" }),
    });
    renderRun(data.run, data.audit_events);
    if (currentThreadId) await loadThread(currentThreadId);
    refreshHistory();
  }

  // Chat events
  els.newChatBtn.addEventListener("click", async () => {
    stopPolling();
    currentThreadId = null;
    currentRun = null;
    currentAuditEvents = [];
    els.chatThreadTitle.textContent = "New Workflow Chat";
    els.chatThreadMeta.textContent =
      "Ask for a browser task; I will propose a workflow plan and wait for your approval before running.";
    renderChatMessages([]);
    renderRun(null, []);
    renderThreadsList();
    renderHistoryList();
  });

  els.toggleOptionsBtn.addEventListener("click", () => {
    if (els.chatOptionsWrap) {
      els.chatOptionsWrap.classList.toggle("collapsed");
    } else if (els.chatOptionsPanel) {
      els.chatOptionsPanel.classList.toggle("hidden");
    }
  });

  els.chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      els.chatForm.requestSubmit();
    }
  });

  els.chatForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = els.chatInput.value.trim();
    if (!text) return;
    els.chatError.textContent = "";
    els.chatSendBtn.disabled = true;

    try {
      if (!currentThreadId) {
        const created = await apiFetch("/api/chat/threads", {
          method: "POST",
          body: JSON.stringify({ title: "New Workflow Chat" }),
        });
        currentThreadId = created.thread.thread_id;
      }
      const bundle = await apiFetch(`/api/chat/threads/${currentThreadId}/messages`, {
        method: "POST",
        body: JSON.stringify({
          message: text,
          starting_url: els.startingUrlInput.value.trim() || null,
          allowed_domains: els.allowedDomainsInput.value.trim() || null,
          output_format: els.outputFormatSelect.value,
          preview_role: activePreviewRole || null,
        }),
      });
      activePreviewRole = null;
      els.chatInput.value = "";
      applyThreadBundle(bundle);
      await refreshThreads();
      await refreshHistory();
    } catch (err) {
      els.chatError.textContent = err.message;
    } finally {
      els.chatSendBtn.disabled = false;
    }
  });

  document.addEventListener("click", (e) => {
    const btn = e.target.closest(".starter-card[data-preset], .empty-example-btn[data-preset]");
    if (!btn) return;
    const p = PRESETS[btn.getAttribute("data-preset")];
    if (!p) return;
    if (window.SpatialMotion && typeof window.SpatialMotion.morphPromptToComposer === "function") {
      window.SpatialMotion.morphPromptToComposer(btn, els.chatInput, p.prompt);
    }
    els.chatInput.value = p.prompt;
    activePreviewRole = p.preview_role || null;
    els.startingUrlInput.value = p.starting_url || "";
    els.allowedDomainsInput.value = p.allowed_domains || "";
    els.outputFormatSelect.value = p.output_format || "markdown";
    if (p.starting_url || p.allowed_domains) {
      if (els.chatOptionsWrap) {
        els.chatOptionsWrap.classList.remove("collapsed");
      } else if (els.chatOptionsPanel) {
        els.chatOptionsPanel.classList.remove("hidden");
      }
    }
    els.chatInput.focus();
  });

  // Mobile bottom pane navigation
  if (els.mobileBottomNav) {
    const shell = document.querySelector(".studio-shell");
    if (shell) shell.setAttribute("data-mobile-pane", "chat");
    els.mobileBottomNav.querySelectorAll(".mob-nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pane = btn.getAttribute("data-mobile-pane") || "chat";
        const tab = btn.getAttribute("data-mobile-tab");
        if (shell) shell.setAttribute("data-mobile-pane", pane);
        els.mobileBottomNav.querySelectorAll(".mob-nav-btn").forEach((b) =>
          b.classList.toggle("active", b === btn)
        );
        if (tab) switchTab(tab);
      });
    });
  }

  // Ctrl+K Command Palette
  function openCommandPalette() {
    if (!els.cmdPaletteBackdrop || !els.cmdPaletteInput) return;
    els.cmdPaletteBackdrop.classList.remove("hidden");
    els.cmdPaletteInput.value = "";
    renderCommandPaletteItems("");
    els.cmdPaletteInput.focus();
  }
  function closeCommandPalette() {
    if (els.cmdPaletteBackdrop) els.cmdPaletteBackdrop.classList.add("hidden");
  }
  function renderCommandPaletteItems(query) {
    if (!els.cmdPaletteList) return;
    const q = (query || "").trim().toLowerCase();
    const baseCmds = [
      { id: "new_chat", label: "New chat", hint: "Start fresh workflow thread" },
      { id: "open_app_state", label: "Open App State", hint: "Inspect live SQLite ledger" },
      { id: "verify_audit", label: "Verify Audit Integrity", hint: "Check SHA-256 hash chain" },
      { id: "reset_demo", label: "Reset demo", hint: "Restore seeded database state" },
    ];
    const runCmds = (allRuns || []).slice(0, 8).map((r) => ({
      id: `run:${r.run_id}`,
      label: `Open run: ${(r.plan && r.plan.workflow_name) || r.prompt}`,
      hint: `${r.status} · ${r.run_id}`,
    }));
    const items = [...baseCmds, ...runCmds].filter(
      (c) => !q || c.label.toLowerCase().includes(q) || c.hint.toLowerCase().includes(q)
    );
    els.cmdPaletteList.innerHTML = items.length
      ? items
          .map(
            (c) =>
              `<button type="button" class="cmd-item" data-cmd-id="${escapeHtml(c.id)}"><strong>${escapeHtml(c.label)}</strong><span class="muted">${escapeHtml(c.hint)}</span></button>`
          )
          .join("")
      : '<p class="muted" style="padding:10px;">No matching commands.</p>';

    els.cmdPaletteList.querySelectorAll(".cmd-item").forEach((btn) =>
      btn.addEventListener("click", async () => {
        const cid = btn.getAttribute("data-cmd-id") || "";
        closeCommandPalette();
        if (cid === "new_chat" && els.newChatBtn) {
          els.newChatBtn.click();
        } else if (cid === "open_app_state") {
          switchTab("appstate");
        } else if (cid === "verify_audit") {
          switchTab("audit");
          if (els.verifyAuditBtn) els.verifyAuditBtn.click();
        } else if (cid === "reset_demo") {
          await apiFetch("/api/demo/reset", { method: "POST" });
          showToast("Demo database reset to seeded state");
          refreshStarters();
          if (document.getElementById("tab-appstate")?.classList.contains("active")) refreshAppStateTab();
        } else if (cid.startsWith("run:")) {
          const rid = cid.slice(4);
          const detail = await apiFetch(`/api/runs/${rid}?record_view=true`);
          renderRun(detail.run, detail.audit_events);
          switchTab("workflow");
        }
      })
    );
  }
  if (els.cmdPaletteInput) {
    els.cmdPaletteInput.addEventListener("input", () =>
      renderCommandPaletteItems(els.cmdPaletteInput.value)
    );
  }
  if (els.cmdPaletteBackdrop) {
    els.cmdPaletteBackdrop.addEventListener("click", (e) => {
      if (e.target === els.cmdPaletteBackdrop) closeCommandPalette();
    });
  }
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (els.cmdPaletteBackdrop && !els.cmdPaletteBackdrop.classList.contains("hidden")) {
        closeCommandPalette();
      } else {
        openCommandPalette();
      }
    } else if (e.key === "Escape") {
      closeCommandPalette();
    }
  });

  // Visual Plan Editor helpers
  function buildVisualStepRow(step, idx) {
    const categories = ["navigate", "read_only", "extract", "form_input", "consequential", "app_action"];
    const opts = categories
      .map((c) => `<option value="${c}" ${step.action_category === c ? "selected" : ""}>${c}</option>`)
      .join("");
    const actionNames = availableActions.map((a) => a.name);
    if (step.action_name && !actionNames.includes(step.action_name)) {
      actionNames.push(step.action_name);
    }
    const actionOpts = ['<option value="">-- select app action --</option>']
      .concat(
        actionNames.map(
          (name) =>
            `<option value="${escapeHtml(name)}" ${step.action_name === name ? "selected" : ""}>${escapeHtml(name)}</option>`
        )
      )
      .join("");
    return `
      <div class="visual-step-card" data-step-idx="${idx}">
        <div class="visual-step-head">
          <strong>Step ${idx + 1} (${escapeHtml(step.id)})</strong>
          <button type="button" class="btn btn-small remove-step-btn">Remove</button>
        </div>
        <div class="grid-2">
          <div><label>Step ID</label><input type="text" class="vs-id" value="${escapeHtml(step.id)}" /></div>
          <div><label>Category</label><select class="vs-category">${opts}</select></div>
        </div>
        <div class="grid-2">
          <div><label>Title</label><input type="text" class="vs-title" value="${escapeHtml(step.title)}" /></div>
          <div><label>Target URL</label><input type="text" class="vs-url" value="${escapeHtml(step.target_url || "")}" /></div>
        </div>
        <div class="grid-2">
          <div><label>App Action Name (if app_action)</label><select class="vs-action-name">${actionOpts}</select></div>
          <div><label>App Action Params JSON</label><input type="text" class="vs-action-params" value="${escapeHtml(JSON.stringify(step.action_params || {}))}" /></div>
        </div>
        <label>Purpose</label>
        <input type="text" class="vs-purpose" value="${escapeHtml(step.purpose)}" />
        <label>Browser Goal</label>
        <textarea rows="2" class="vs-goal">${escapeHtml(step.browser_goal)}</textarea>
        <div class="grid-2">
          <div><label>Expected Result</label><input type="text" class="vs-expected" value="${escapeHtml(step.expected_result)}" /></div>
          <div><label>Required Fields</label><input type="text" class="vs-fields" value="${escapeHtml((step.required_fields || []).join(", "))}" /></div>
        </div>
        <label class="checkbox-label" style="margin-top:6px;">
          <input type="checkbox" class="vs-approval" ${step.requires_approval ? "checked" : ""} />
          <span>Requires explicit user approval</span>
        </label>
      </div>`;
  }

  function populateVisualEditor(plan) {
    els.editWorkflowName.value = plan.workflow_name || "";
    els.editDomainsInput.value = (plan.allowed_domains || []).join(", ");
    els.editCompletionCriteria.value = (plan.verification && plan.verification.completion_criteria) || "";
    els.visualStepsContainer.innerHTML = (plan.steps || []).map((s, idx) => buildVisualStepRow(s, idx)).join("");
    els.visualStepsContainer.querySelectorAll(".remove-step-btn").forEach((btn) =>
      btn.addEventListener("click", () => btn.closest(".visual-step-card").remove())
    );
  }

  function collectPlanFromVisualEditor() {
    const base = JSON.parse(JSON.stringify(currentRun.plan));
    base.workflow_name = els.editWorkflowName.value.trim();
    base.allowed_domains = els.editDomainsInput.value.split(/[\s,;]+/).map((s) => s.trim()).filter(Boolean);
    base.verification = base.verification || {};
    base.verification.completion_criteria = els.editCompletionCriteria.value.trim();
    const cards = els.visualStepsContainer.querySelectorAll(".visual-step-card");
    base.steps = Array.from(cards).map((card) => {
      let parsedParams = {};
      const rawParams = card.querySelector(".vs-action-params").value.trim();
      if (rawParams) {
        parsedParams = JSON.parse(rawParams);
      }
      return {
        id: card.querySelector(".vs-id").value.trim(),
        title: card.querySelector(".vs-title").value.trim(),
        purpose: card.querySelector(".vs-purpose").value.trim(),
        browser_goal: card.querySelector(".vs-goal").value.trim(),
        target_url: card.querySelector(".vs-url").value.trim() || null,
        action_category: card.querySelector(".vs-category").value,
        action_name: card.querySelector(".vs-action-name").value.trim() || null,
        action_params: parsedParams,
        expected_result: card.querySelector(".vs-expected").value.trim(),
        required_fields: card.querySelector(".vs-fields").value.split(",").map((s) => s.trim()).filter(Boolean),
        requires_approval: card.querySelector(".vs-approval").checked,
      };
    });
    return base;
  }

  els.editPlanBtn.addEventListener("click", () => {
    if (!currentRun || !currentRun.plan) return;
    editorMode = "visual";
    els.modeVisualBtn.classList.add("active");
    els.modeJsonBtn.classList.remove("active");
    els.visualEditorPane.classList.remove("hidden");
    els.jsonEditorPane.classList.add("hidden");
    populateVisualEditor(currentRun.plan);
    els.editPlanJson.value = JSON.stringify(currentRun.plan, null, 2);
    els.editError.textContent = "";
    els.planReadonlyView.classList.add("hidden");
    els.planEditView.classList.remove("hidden");
  });

  els.modeVisualBtn.addEventListener("click", () => {
    try {
      populateVisualEditor(JSON.parse(els.editPlanJson.value));
      editorMode = "visual";
      els.modeVisualBtn.classList.add("active");
      els.modeJsonBtn.classList.remove("active");
      els.visualEditorPane.classList.remove("hidden");
      els.jsonEditorPane.classList.add("hidden");
    } catch (err) {
      els.editError.textContent = "Fix JSON syntax first: " + err.message;
    }
  });

  els.modeJsonBtn.addEventListener("click", () => {
    els.editPlanJson.value = JSON.stringify(collectPlanFromVisualEditor(), null, 2);
    editorMode = "json";
    els.modeJsonBtn.classList.add("active");
    els.modeVisualBtn.classList.remove("active");
    els.jsonEditorPane.classList.remove("hidden");
    els.visualEditorPane.classList.add("hidden");
  });

  els.addStepBtn.addEventListener("click", () => {
    const idx = els.visualStepsContainer.querySelectorAll(".visual-step-card").length;
    const newStep = {
      id: `step_${idx + 1}`,
      title: "New browser step",
      purpose: "Inspect target page",
      browser_goal: "Visit allowed page and collect requested evidence.",
      target_url: "",
      action_category: "extract",
      expected_result: "Verified facts and source URLs",
      required_fields: ["source_urls"],
      requires_approval: false,
    };
    els.visualStepsContainer.insertAdjacentHTML("beforeend", buildVisualStepRow(newStep, idx));
    els.visualStepsContainer.querySelectorAll(".remove-step-btn").forEach((btn) =>
      btn.addEventListener("click", () => btn.closest(".visual-step-card").remove())
    );
  });

  els.cancelEditBtn.addEventListener("click", () => {
    els.planEditView.classList.add("hidden");
    els.planReadonlyView.classList.remove("hidden");
  });

  els.saveEditBtn.addEventListener("click", async () => {
    if (!currentRun) return;
    els.editError.textContent = "";
    try {
      const updatedPlan =
        editorMode === "json" ? JSON.parse(els.editPlanJson.value) : collectPlanFromVisualEditor();
      const data = await apiFetch(`/api/runs/${currentRun.run_id}/plan`, {
        method: "PUT",
        body: JSON.stringify(updatedPlan),
      });
      els.planEditView.classList.add("hidden");
      els.planReadonlyView.classList.remove("hidden");
      renderRun(data.run, data.audit_events);
      refreshHistory();
      showToast("Plan changes saved");
    } catch (err) {
      els.editError.textContent = err.message;
    }
  });

  els.approvePlanBtn.addEventListener("click", async () => {
    if (!currentRun) return;
    const data = await apiFetch(`/api/runs/${currentRun.run_id}/approve-plan`, { method: "POST" });
    renderRun(data.run, data.audit_events);
    refreshHistory();
    showToast("Plan approved");
  });

  els.rejectPlanBtn.addEventListener("click", rejectCurrentPlan);
  els.runPlanBtn.addEventListener("click", () => approveAndRun());

  els.stopRunBtn.addEventListener("click", async () => {
    if (!currentRun) return;
    const data = await apiFetch(`/api/runs/${currentRun.run_id}/cancel`, { method: "POST" });
    renderRun(data.run, data.audit_events);
    if (currentThreadId) await loadThread(currentThreadId);
    refreshHistory();
    showToast("Run cancelled");
  });

  async function approvePendingAction() {
    if (!currentRun || !currentRun.pending_approval) return;
    const data = await apiFetch(
      `/api/runs/${currentRun.run_id}/approvals/${currentRun.pending_approval.approval_id}`,
      {
        method: "POST",
        body: JSON.stringify({ decision: "approve", reason: "Explicitly approved in UI" }),
      }
    );
    els.approvalBanner.classList.add("is-hold-complete");
    setTimeout(() => els.approvalBanner.classList.remove("is-hold-complete"), 360);
    renderRun(data.run, data.audit_events);
    refreshStarters();
  }

  function bindSpatialMotionHooks() {
    if (window.SpatialMotion && typeof window.SpatialMotion.attachHoldToApprove === "function" && els.approveActionBtn) {
      window.SpatialMotion.attachHoldToApprove(els.approveActionBtn, {
        durationMs: 800,
        onComplete: approvePendingAction,
      });
    }
    updateTabInkBar();
  }

  window.addEventListener("spatial-motion-ready", bindSpatialMotionHooks);
  bindSpatialMotionHooks();

  els.approveActionBtn.addEventListener("click", () => {
    if (els.approveActionBtn.dataset.holdBound === "1") return;
    approvePendingAction();
  });

  els.rejectActionBtn.addEventListener("click", async () => {
    if (!currentRun || !currentRun.pending_approval) return;
    const data = await apiFetch(
      `/api/runs/${currentRun.run_id}/approvals/${currentRun.pending_approval.approval_id}`,
      {
        method: "POST",
        body: JSON.stringify({ decision: "reject", reason: "Rejected in UI" }),
      }
    );
    renderRun(data.run, data.audit_events);
  });

  if (els.editApprovalStepBtn) {
    els.editApprovalStepBtn.addEventListener("click", async () => {
      if (!currentRun || !currentRun.pending_approval) return;
      const data = await apiFetch(
        `/api/runs/${currentRun.run_id}/approvals/${currentRun.pending_approval.approval_id}`,
        {
          method: "POST",
          body: JSON.stringify({ decision: "reject", reason: "Paused to edit step in Studio" }),
        }
      );
      renderRun(data.run, data.audit_events);
      switchTab("workflow");
      if (els.editPlanBtn && !els.editPlanBtn.disabled) els.editPlanBtn.click();
    });
  }

  els.toggleRawBtn.addEventListener("click", () => {
    showRawOutput = !showRawOutput;
    els.toggleRawBtn.textContent = showRawOutput ? "Rendered" : "Raw";
    els.finalOutputPre.classList.toggle("hidden", !showRawOutput);
    els.finalOutputRendered.classList.toggle("hidden", showRawOutput);
  });

  els.copyOutputBtn.addEventListener("click", async () => {
    if (!currentRun || !currentRun.final_output) return;
    await navigator.clipboard.writeText(currentRun.final_output);
    showToast("Copied to clipboard");
  });

  els.historySearch.addEventListener("input", renderHistoryList);
  if (els.runsStatusFilter) {
    els.runsStatusFilter.addEventListener("change", renderHistoryList);
  }
  els.refreshRunsBtn.addEventListener("click", refreshHistory);
  els.refreshThreadsBtn.addEventListener("click", refreshThreads);

  // Settings & API Keys Drawer
  function applySettingsToUI(data) {
    const vals = data.values || {};
    els.setLlmProvider.value = vals.llm_provider || "auto";
    els.setLlmModel.value = vals.llm_model || "";
    els.setOpenaiBaseUrl.value = vals.openai_base_url || "";
    els.setBrowserMode.value = vals.browser_mode || "local_chromium";
    els.setPlannerMode.value = vals.planner_mode || "auto";
    els.setBrowserPath.value = vals.browser_executable_path || "";
    els.setMaxWfSteps.value = vals.max_workflow_steps ?? 8;
    els.setMaxBuSteps.value = vals.max_browser_steps_per_step ?? 12;
    els.setStepTimeout.value = vals.step_timeout_seconds ?? 120;
    els.setRunTimeout.value = vals.run_timeout_seconds ?? 480;
    els.setHeadless.checked = Boolean(vals.browser_headless);
    if (els.setAutoApproveLowWrite) {
      els.setAutoApproveLowWrite.checked = vals.auto_approve_low_write !== false;
    }
    if (els.setEnableBrowserConnector) {
      els.setEnableBrowserConnector.checked = vals.enable_browser_connector !== false;
    }
    document.querySelectorAll(".browser-only-ui").forEach((el) => {
      el.classList.toggle("hidden", vals.enable_browser_connector === false);
    });
    els.setAllowLocalhost.checked = Boolean(vals.allow_localhost_targets);
    els.setTelemetry.checked = Boolean(vals.anonymized_telemetry);

    pendingClearKeys.clear();
    [els.keyOpenai, els.keyAnthropic, els.keyGoogle, els.keyGemini, els.keyBu].forEach(
      (inp) => (inp.value = "")
    );

    Object.entries(data.keys || {}).forEach(([k, info]) => {
      const badge = document.getElementById(`status-${k}`);
      if (!badge) return;
      if (info.configured) {
        badge.textContent = `Configured (${info.masked})`;
        badge.classList.add("set");
      } else {
        badge.textContent = "Not set";
        badge.classList.remove("set");
      }
    });

    if (data.has_model_credentials && data.resolved_provider) {
      els.openSettingsPill.className = "status-pill pill-ok";
      els.modelStatusText.textContent = `${data.resolved_provider} / ${data.resolved_model}`;
    } else {
      els.openSettingsPill.className = "status-pill pill-warn";
      els.modelStatusText.textContent = "No LLM Key Set (Heuristic)";
    }
    els.browserStatusText.textContent = vals.browser_mode || "local_chromium";
    if (data.data_disclosure) els.disclosureText.textContent = data.data_disclosure;
  }

  function openAnimatedDrawer(backdrop, drawer) {
    if (!backdrop || !drawer) return;
    backdrop.classList.remove("hidden");
    drawer.classList.remove("hidden");
    requestAnimationFrame(() => {
      backdrop.classList.add("open");
      drawer.classList.add("open");
    });
  }

  function closeAnimatedDrawer(backdrop, drawer) {
    if (!backdrop || !drawer) return;
    backdrop.classList.remove("open");
    drawer.classList.remove("open");
    setTimeout(() => {
      if (!drawer.classList.contains("open")) {
        backdrop.classList.add("hidden");
        drawer.classList.add("hidden");
      }
    }, 260);
  }

  async function openSettingsDrawer() {
    els.settingsFeedback.classList.add("hidden");
    els.readinessBox.classList.add("hidden");
    openAnimatedDrawer(els.settingsBackdrop, els.settingsDrawer);
    try {
      applySettingsToUI(await apiFetch("/api/settings"));
    } catch (err) {
      els.settingsFeedback.className = "alert alert-error";
      els.settingsFeedback.textContent = err.message;
      els.settingsFeedback.classList.remove("hidden");
    }
  }

  function closeSettingsDrawer() {
    closeAnimatedDrawer(els.settingsBackdrop, els.settingsDrawer);
  }

  if (els.openSettingsBtn) els.openSettingsBtn.addEventListener("click", openSettingsDrawer);
  if (els.openSettingsEnvBtn) els.openSettingsEnvBtn.addEventListener("click", openSettingsDrawer);
  if (els.openSettingsPill) els.openSettingsPill.addEventListener("click", openSettingsDrawer);
  els.closeSettingsBtn.addEventListener("click", closeSettingsDrawer);
  els.settingsBackdrop.addEventListener("click", closeSettingsDrawer);

  // Header Popovers & Dismissible Data Notice
  function toggleHeaderPopover(btn, popover) {
    if (!btn || !popover) return;
    const isHidden = popover.classList.contains("hidden");
    [els.envPopover, els.accountMenuPopover].forEach((p) => {
      if (p) p.classList.add("hidden");
    });
    if (isHidden) {
      popover.classList.remove("hidden");
      btn.setAttribute("aria-expanded", "true");
    } else {
      btn.setAttribute("aria-expanded", "false");
    }
  }

  if (els.envPopoverBtn && els.envPopover) {
    els.envPopoverBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleHeaderPopover(els.envPopoverBtn, els.envPopover);
    });
  }
  if (els.accountMenuBtn && els.accountMenuPopover) {
    els.accountMenuBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleHeaderPopover(els.accountMenuBtn, els.accountMenuPopover);
    });
  }
  document.addEventListener("click", (e) => {
    if (els.envPopover && !els.envPopover.contains(e.target) && e.target !== els.envPopoverBtn) {
      els.envPopover.classList.add("hidden");
    }
    if (
      els.accountMenuPopover &&
      !els.accountMenuPopover.contains(e.target) &&
      e.target !== els.accountMenuBtn
    ) {
      els.accountMenuPopover.classList.add("hidden");
    }
  });

  function setNoticeDismissed(dismissed) {
    if (!els.disclosureBar || !els.openNoticeBtn) return;
    els.disclosureBar.classList.toggle("hidden", dismissed);
    els.openNoticeBtn.classList.toggle("hidden", !dismissed);
    try {
      sessionStorage.setItem("bf_notice_dismissed", dismissed ? "1" : "0");
    } catch (_err) {}
  }

  if (els.dismissNoticeBtn && els.openNoticeBtn) {
    try {
      if (sessionStorage.getItem("bf_notice_dismissed") === "1") {
        setNoticeDismissed(true);
      }
    } catch (_err) {}
    els.dismissNoticeBtn.addEventListener("click", () => setNoticeDismissed(true));
    els.openNoticeBtn.addEventListener("click", () => setNoticeDismissed(false));
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeSettingsDrawer();
      if (els.envPopover) els.envPopover.classList.add("hidden");
      if (els.accountMenuPopover) els.accountMenuPopover.classList.add("hidden");
    }
  });

  document.querySelectorAll(".toggle-vis").forEach((btn) => {
    btn.addEventListener("click", () => {
      const inp = document.getElementById(btn.getAttribute("data-target"));
      if (!inp) return;
      const isPass = inp.type === "password";
      inp.type = isPass ? "text" : "password";
      btn.textContent = isPass ? "Hide" : "Show";
    });
  });

  document.querySelectorAll(".clear-key-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const k = btn.getAttribute("data-key");
      if (!k) return;
      pendingClearKeys.add(k);
      const badge = document.getElementById(`status-${k}`);
      if (badge) {
        badge.textContent = "Will clear on save";
        badge.classList.remove("set");
      }
      const row = btn.closest(".key-row");
      const inp = row && row.querySelector("input");
      if (inp) inp.value = "";
    });
  });

  els.settingsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.saveSettingsBtn.disabled = true;
    els.settingsFeedback.classList.add("hidden");
    try {
      const updated = await apiFetch("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          llm_provider: els.setLlmProvider.value,
          llm_model: els.setLlmModel.value.trim(),
          openai_base_url: els.setOpenaiBaseUrl.value.trim(),
          openai_api_key: els.keyOpenai.value.trim() || null,
          anthropic_api_key: els.keyAnthropic.value.trim() || null,
          google_api_key: els.keyGoogle.value.trim() || null,
          gemini_api_key: els.keyGemini.value.trim() || null,
          browser_use_api_key: els.keyBu.value.trim() || null,
          clear_keys: Array.from(pendingClearKeys),
          browser_mode: els.setBrowserMode.value,
          planner_mode: els.setPlannerMode.value,
          browser_executable_path: els.setBrowserPath.value.trim(),
          max_workflow_steps: Number(els.setMaxWfSteps.value) || 8,
          max_browser_steps_per_step: Number(els.setMaxBuSteps.value) || 12,
          step_timeout_seconds: Number(els.setStepTimeout.value) || 120,
          run_timeout_seconds: Number(els.setRunTimeout.value) || 480,
          browser_headless: els.setHeadless.checked,
          auto_approve_low_write: els.setAutoApproveLowWrite
            ? els.setAutoApproveLowWrite.checked
            : true,
          enable_browser_connector: els.setEnableBrowserConnector
            ? els.setEnableBrowserConnector.checked
            : true,
          allow_localhost_targets: els.setAllowLocalhost.checked,
          anonymized_telemetry: els.setTelemetry.checked,
        }),
      });
      applySettingsToUI(updated);
      els.settingsFeedback.className = "alert alert-ok";
      els.settingsFeedback.textContent = "Settings and API keys saved to .env and applied live.";
      els.settingsFeedback.classList.remove("hidden");
      showToast("Settings saved");
    } catch (err) {
      els.settingsFeedback.className = "alert alert-error";
      els.settingsFeedback.textContent = err.message;
      els.settingsFeedback.classList.remove("hidden");
    } finally {
      els.saveSettingsBtn.disabled = false;
    }
  });

  els.testReadinessBtn.addEventListener("click", async () => {
    els.testReadinessBtn.disabled = true;
    els.readinessBox.classList.add("hidden");
    try {
      const res = await apiFetch("/api/settings/test", { method: "POST" });
      els.readinessBox.innerHTML =
        `<div><strong>Browser:</strong> ${res.browser_ready ? "Ready" : "Not Ready"} — ${escapeHtml(res.browser_detail)}</div>` +
        `<div style="margin-top:4px;"><strong>Model:</strong> ${res.model_ready ? "Ready" : "Needs Setup"} — ${escapeHtml(res.model_detail)}</div>`;
      els.readinessBox.classList.remove("hidden");
    } catch (err) {
      els.readinessBox.textContent = err.message;
      els.readinessBox.classList.remove("hidden");
    } finally {
      els.testReadinessBtn.disabled = false;
    }
  });

  if (els.saveTokenBtn && els.authTokenInput) {
    els.authTokenInput.value = localStorage.getItem("workflow_auth_token") || "";
    els.saveTokenBtn.addEventListener("click", async () => {
      localStorage.setItem("workflow_auth_token", els.authTokenInput.value.trim());
      try {
        const cfg = await apiFetch("/api/config");
        els.rolePill.textContent = `Role: ${cfg.role}`;
        refreshThreads();
        refreshHistory();
        showToast(`Signed in as ${cfg.role}`);
      } catch (err) {
        showToast(err.message);
      }
    });
  }

  if (els.studioLogoutBtn) {
    els.studioLogoutBtn.addEventListener("click", async () => {
      await apiFetch("/api/auth/logout", { method: "POST" }).catch(() => {});
      localStorage.removeItem("workflow_auth_token");
      window.location.href = "/login";
    });
  }

  async function refreshActions() {
    try {
      const data = await apiFetch("/api/actions");
      availableActions = data.actions || [];
    } catch (_err) {
      availableActions = [];
    }
  }

  async function refreshStarters() {
    try {
      const data = await apiFetch("/api/starters");
      const items = data.starters || [];
      if (!items.length) return;
      items.forEach((s) => {
        PRESETS[s.id] = {
          prompt: s.prompt,
          starting_url: s.starting_url || "",
          allowed_domains: s.allowed_domains || "",
          output_format: s.output_format || "markdown",
          preview_role: s.preview_role || null,
        };
      });
      const grid = document.getElementById("starter-grid");
      if (grid) {
        grid.innerHTML = items
          .map(
            (s, i) => `
          <button type="button" class="starter-card${s.browser_only ? " starter-card-wide browser-only-ui" : ""}" data-preset="${escapeHtml(s.id)}" style="--stagger-i: ${i};">
            <div class="starter-card-inner">
              <span class="corner-brackets" aria-hidden="true"></span>
              <div class="starter-card-head">
                <strong>${escapeHtml(s.title)}</strong>
              </div>
              <span>${escapeHtml(s.subtitle)}</span>
            </div>
          </button>`
          )
          .join("");
      }
      const emptyBox = document.getElementById("empty-example-btns");
      if (emptyBox) {
        emptyBox.innerHTML = items
          .slice(0, 3)
          .map(
            (s) =>
              `<button type="button" class="btn btn-secondary btn-small empty-example-btn" data-preset="${escapeHtml(s.id)}">${escapeHtml(s.title)}</button>`
          )
          .join("");
      }
    } catch (_err) {
      // Keep fallback presets on transient error
    }
  }

  refreshActions();
  refreshStarters();
  refreshThreads();
  refreshHistory();
})();
