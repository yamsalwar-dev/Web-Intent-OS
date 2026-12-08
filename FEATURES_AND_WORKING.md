# BrowserFlow Studio (WebIntentOS) — Implemented Features & System Working

BrowserFlow Studio is an intent-native conversational web and application orchestration platform built with **FastAPI**, **SQLite**, **Pydantic**, **`browser-use`**, and a modern **Next.js (App Router) + TypeScript + Tailwind CSS + shadcn/ui (Radix UI) + TanStack Query + Motion** frontend (`frontend/`). Rather than forcing users to manually navigate menus, filters, or forms, it converts natural-language goals into an inspectable shortest-path **flowchart workflow**, enforces role scopes and human approval gates, executes internal app actions or local Chromium browser steps safely, verifies real SQLite diffs and postconditions, and maintains a tamper-evident hash-chained audit trail.

---

## 1. Entry Flow, Pages, Authentication & User Isolation

| Route | Next.js / FastAPI Handler | Purpose |
|---|---|---|
| `GET /` | `frontend/src/app/page.tsx` (`LandingView`) | Server-rendered (SSR) Spatial Intent OS showcase with playable `workflow_graph // live_preview` Bezier sandbox (`Replay Execution` & interactive `Approve Mutation`), magnetic `Launch Studio` CTA, scroll-linked 3D Bento cards, live action/run counts, and `Sign in` link. |
| `GET /login` | `frontend/src/app/login/page.tsx` | Email & password sign-in form using TanStack Query mutation posting to `POST /api/auth/login`. Redirects safely to `next` (default `/studio`). |
| `GET /register` | `frontend/src/app/register/page.tsx` | Self-service operator registration form posting to `POST /api/auth/register` before entering `/studio`. |
| `GET /studio` | `frontend/src/app/studio/page.tsx` (`StudioWorkspace`) | Full 3-pane Spatial Intent Studio workspace with SSR session check (`redirect("/login?next=/studio")` when unauthenticated in `token_roles` mode), TanStack Query polling (`refetchInterval`), shadcn/ui Radix Popovers/Dialogs/Tabs, and Motion physics. |
| `GET /demo` | `frontend/src/app/demo/page.tsx` | Live Business App State console showing the 7 SQLite business tables (`demo_payments`, `demo_refunds`, `demo_customers`, `demo_products`, `demo_orders`, `demo_invoices`, `demo_reports`), manual record creation, fault-injection controls, and workspace reset. |

### User Accounts, Security & Tenant Isolation (`app/db.py`, `app/security.py`, `app/main.py`)
- **Password Storage**: Upgraded salted `hashlib.scrypt` (`scrypt$131072$...` parameters `n=131072, r=8, p=1`) with legacy `scrypt` transparent auto-rehash on successful login and constant-time `hmac.compare_digest` verification.
- **Sessions & CSRF**: Opaque `bfs_...` session tokens in `user_sessions` (SQLite), delivered in an `HttpOnly`, `SameSite=Lax` cookie (`bf_session`) alongside a non-HttpOnly `bf_csrf` double-submit CSRF cookie verified via `X-CSRF-Token` on cookie-authenticated unsafe requests.
- **Rate Limiting**: In-memory sliding-window throttling on `POST /api/auth/login` returning `429 Too Many Requests` when exceeded.
- **Per-User Data Isolation**: Authenticated accounts (identified by email actor) receive isolated partitions across chat threads, workflow runs, approvals, audit logs, and seeded 7-table demo business state via composite `(owner_actor, <pk>)` database keys and `require_resource_access`. Static token / `local_owner` mode uses `"workspace"`.
- **Role-Based Access Control (`Role`, `ROLE_SCOPES`)**:
  - `owner`: Full wildcard (`*`) scopes across reads, writes, consequential mutations, and `.env` Settings drawer.
  - `operator`: Plan, approve, edit, and execute operational workflows (`payments:read`, `payments:retry`, `payments:refund` up to `operator_refund_limit`, `reports:*`, `customers:*`, `orders:read`, `catalog:read`, `browser:*`); blocked (`403`) from `.env` settings and owner-threshold refunds.
  - `viewer`: Strictly read-only scopes (`payments:read`, `reports:read`, `catalog:read`, `customers:read`, `orders:read`, `browser:read`); blocked (`403`) from mutating endpoints and step execution.

---

## 2. Intent Understanding, Shortest-Path Planning & Business App Engine

### A. Conversational Router (`app/chat_service.py` — `ChatService`)
Each chat message sent to `POST /api/chat/threads/{thread_id}/messages` classifies into:
1. **`normal_chat`**: Direct helpful conversational answers without unnecessary workflows.
2. **`followup_qa`**: Answers follow-up questions referencing the active run's verified output or extracted evidence.
3. **`workflow_task`**: Generates a human-readable run title and structured `WorkflowPlan`, renders both chat cards and flowchart topology, and waits for explicit approval (`Draft`) or executes/gates safely.

### B. Structured Intent Extraction & Clarification (`app/planner.py` — `WorkflowPlanner`)
- **`extract_intent_frame` -> `IntentFrame`**: Deterministically (or enhanced by LLM) extracts `goal_type`, entities (`payment_id`, `customer_id`, `order_id`, `product_names`, `amount`, `month`), `confidence`, and `missing_slots`.
- **Dynamic Clarification (`ClarificationRequest`)**:
  - `entity`: When a customer has multiple candidate records (e.g., multiple failed payments for *Northstar Labs*), lists concrete selectable chips.
  - `parameter`: When a mutating goal lacks required entity IDs (e.g., refund/retry without `payment_id`, customer flag without `customer_id`).
  - `ambiguity`: When an open-ended prompt (`"Fix billing issue"`) could map to multiple operations.
  - `site`: When an external browser request omits target website domains (returns `suggested_sites` cards).
- **Weighted Dijkstra Shortest-Path Planning (`ActionRegistry.find_shortest_path`, `PathExplanation`)**:
  - Computes minimal-cost valid action sequences over `requires_facts` -> `produces_facts` dependencies, skipping redundant reads when entities are already known (e.g., 1-step `inspect_payment_failure` when `PAY-1002` is given vs 2-step `list_payments -> inspect_payment_failure` otherwise).
  - Returns structured `PathExplanation` (`chosen_path`, `total_cost`, `step_reasons`, `skipped_steps`, `alternatives`) displayed in the Studio **Why this path?** drawer.

### C. Registered Business Actions & 7-Table Store (`app/action_registry.py`, `app/demo_app.py`)
Seeded per tenant (`DemoAppStore`) across `demo_payments`, `demo_refunds` (UNIQUE `idempotency_key`), `demo_customers`, `demo_products` (catalog including `Sony WH-1000XM5`, `Bose QC Ultra`, `Apple AirPods Max`), `demo_orders`, `demo_invoices`, and `demo_reports`:
- **Payments & Gateway**: `list_payments`, `get_payment`, `inspect_payment_failure`, `check_gateway_status`, `analyze_gateway_logs`, `retry_payment`, `refund_payment` (idempotent & consequential), `update_payment_status`.
- **Customers & Orders**: `get_customer`, `flag_customer_for_review`, `unflag_customer_review`, `get_order`.
- **Reports**: `query_monthly_metrics`, `summarize_failure_breakdown`, `save_monthly_report`, `export_report`.
- **Catalog**: `list_products`, `get_product_details`, `compare_products`.
- **Dynamic Starters**: `GET /api/starters` builds Studio starter prompts dynamically from live workspace payment/customer/product records, refreshing after runs finish or demo data resets.
- **Optional Browser Connector**: Controlled by `ENABLE_BROWSER_CONNECTOR` (setting `enable_browser_connector`). When disabled, hides browser-only UI controls and blocks external browser steps cleanly.

---

## 3. Policy Gates, Real State Diffs, Failure Recovery & Tamper-Evident Audit

### A. Policy Validation & Anti-Bypass (`app/validator.py`, `app/security.py`)
- Rejects bypass prompts (`text_requests_bypass` — CAPTCHA, paywall, auth/rate-limit evasion).
- Validates URLs (`validate_url` / `is_url_allowed`) against SSRF targets (`127.0.0.1`, `169.254.169.254`, private RFC1918 CIDRs, `.local`/`.internal`), non-HTTP schemes (`file://`, `javascript:`, `data:`), and untrusted domain leaks.
- Sanitizes external page observations (`sanitize_untrusted_text`) to strip potential prompt-injection markers.
- Evaluates risk tiers (`read`, `low_write`, `consequential`) and step scopes (`evaluate_step_permission`), blocking unauthorized actions (`blocked`) or requiring explicit approval (`needs_approval`) with rich `before_after_preview`, `target_record`, `amount_usd`, and `reversible` metadata.

### B. Execution Engine, State Diffs & 4-Rung Recovery (`app/orchestrator.py`)
- Executes `app_action` steps against `DemoAppStore`, snapshots before/after SQLite records into `StepResult.state_diff`, runs postcondition assertions (`postcondition`), and supports `compensation_action` rollback metadata.
- **Consequential Approval Gate**: Pauses at `RunStatus.AWAITING_APPROVAL` bound by `action_fingerprint`. In the Studio UI, `consequential` mutations enforce a **`Hold 0.8s to Approve`** hold interaction (accessible via pointer hold, keyboard hold, or instant reduced-motion/assistive completion).
- **Fault Injection & Recovery (`POST /api/demo/faults`, `/steps/{step_id}/retry`, `/steps/{step_id}/alternate`)**: Supports deterministic transient timeout, schema drift, and missing precondition injection to exercise automatic retry/alternate recovery paths and interactive user recovery choices (`Retry`, `Use alternative path`, `Edit step`, `Ask me`).

### C. Secret Redaction & Tamper-Evident Hash-Chained Audit (`app/security.py`, `app/db.py`, `app/main.py`)
- `redact_text` and `redact_data` scrub API keys (`sk-...`, `bu_...`, `AIza...`), bearer/basic headers, sensitive dict keys, and runtime credentials before persistence.
- `audit_events` appends SHA-256 hash-chained records (`prev_hash` -> `event_hash`).
- `GET /api/audit/verify` recomputes and validates hash-chain integrity across workspace/run events (reporting exact corruption details if modified); `GET /api/runs/{run_id}/audit/export?format=json|csv` exports downloadable audit bundles.

---

## 4. Spatial Intent OS Interface (`frontend/src/`)

- **Next.js App Router + TypeScript + Tailwind CSS v4 + shadcn/ui + TanStack Query**:
  - Same-origin `/api/:path*` proxy in `frontend/next.config.ts` forwarding SSR and client requests cleanly to FastAPI (`BACKEND_URL`), preserving `HttpOnly` sessions and double-submit `bf_csrf` tokens.
  - Reusable shadcn/ui Radix primitives (`Button`, `Badge`, `Card`, `Input`, `Textarea`, `Tabs`, `Popover`, `Dialog`, `Switch`) owned directly inside `frontend/src/components/ui/`.
  - **TanStack Query** (`frontend/src/lib/queries.ts`) manages server state caching, `refetchInterval` live execution polling (`850ms` while active), and cross-view cache invalidation (`threads`, `runs`, `starters`, `demoState`).
- **Architectural Canvas & Materiality**: Off-white drafting surface (`#F4F5F7`) with cursor-parallax isometric dot-matrix grid, 3% SVG noise grain, crisp hairline borders, inner top specular bevels, `Cabinet Grotesk` + `Public Sans` typography, and `JetBrains Mono` telemetry (`frontend/public/fonts/`).
- **Playable Landing Sandbox (`/`)**: Masked hero word reveal, Obsidian-to-Cobalt magnetic CTA button, scroll-linked progress hairline, 3D Bento panels (`±3deg`), and interactive `workflow_graph // live_preview` simulator with clickable `Approve Mutation` gate.
- **Channeled Studio Choreography (`/studio`)**:
  - Starter cards with snapping corner brackets and shared-element prompt morph to the composer (`frontend/src/components/studio/studio-workspace.tsx`).
  - Motion-driven spring tab pill (`Workflow`, `Results`, `App State`, `Audit Trail`), interactive Bezier flowchart canvas + Dijkstra `Why this path?` inspector (`flowchart-canvas.tsx`), `Hold 0.8s to Approve` radial ring button (`hold-approve-button.tsx`), 4-rung failure recovery options, live diff tables, SHA-256 chain verification/export, Owner Settings dialog (`settings-dialog.tsx`), and `Ctrl/Cmd + K` Command Palette.

---

## 5. Key API Endpoints Summary

| Group | Endpoints |
|---|---|
| **Auth** | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| **Config & Settings** | `GET /api/config`, `GET /api/settings`, `PUT /api/settings`, `POST /api/settings/test` |
| **Chat & Planning** | `GET /api/chat/threads`, `POST /api/chat/threads`, `GET /api/chat/threads/{thread_id}`, `POST /api/chat/threads/{thread_id}/messages`, `POST /api/plans` |
| **Runs & Approvals** | `GET /api/runs`, `GET /api/runs/{run_id}`, `GET /api/runs/{run_id}/audit`, `GET /api/audit/verify`, `GET /api/runs/{run_id}/audit/export`, `PUT /api/runs/{run_id}/plan`, `POST /api/runs/{run_id}/approve-plan`, `POST /api/runs/{run_id}/reject-plan`, `POST /api/runs/{run_id}/start`, `POST /api/runs/{run_id}/cancel`, `POST /api/runs/{run_id}/approvals/{approval_id}`, `POST /api/runs/{run_id}/steps/{step_id}/retry`, `POST /api/runs/{run_id}/steps/{step_id}/alternate` |
| **Actions, Starters & Demo App** | `GET /api/actions`, `GET /api/starters`, `GET /api/demo/state`, `POST /api/demo/reset`, `POST /api/demo/faults`, `POST /api/demo/payments` |

---

## 6. How to Run & Verify

```powershell
# Launch full stack (FastAPI backend :8000 + Next.js SSR frontend :3000) via Windows script
.\run.bat

# Or manually in separate terminals:
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
npm --prefix frontend run dev

# Frontend typecheck & production build
npm --prefix frontend run typecheck
npm --prefix frontend run build

# Backend lint, format check, static type check, and full pytest suite
.venv\Scripts\ruff format --check app tests
.venv\Scripts\ruff check app tests
.venv\Scripts\mypy app
.venv\Scripts\pytest -v
```

---

## 7. Current Production Boundary

BrowserFlow Studio is strongest as a local, single-node workflow studio. It converts intent into a permission-checked, approval-gated workflow over a SQLite-backed business app, verifies outcomes against actual database state, and records a tamper-evident audit trail. It is not yet production-hardened: it uses a single SQLite instance, has no multi-tenant isolation, relies on in-process rate limiting, and its browser connector depends on the configured LLM provider and on target sites staying stable.
