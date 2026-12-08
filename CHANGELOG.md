# Changelog

## [2.1.0] - 2026-12-08

### Next.js Frontend Architecture & Domain Validation Fix
- Migrated primary frontend to **Next.js (App Router, SSR)** with **TypeScript** (`strict`), **Tailwind CSS v4**, **shadcn/ui** Radix primitives (`frontend/src/components/ui/`), **TanStack Query v5** (`frontend/src/lib/queries.ts`), and **Motion** (`motion/react`), proxying `/api/*` via `frontend/next.config.ts` and launching end-to-end via `run.bat`.
- Fixed `400 Bad Request` (`"Workflow plan must specify at least one allowed domain before saving or running."`) on `POST /api/chat/threads/{thread_id}/messages`: internal app-action intents now prioritize `ActionRegistry` shortest-path planning ahead of LLM browser fallback in `PLANNER_MODE=auto`, derive domains safely from URLs/prompts, convert ambiguous domainless LLM browser plans into interactive site clarification requests (`suggested_sites`), and fall back cleanly when LLM outputs fail validation.

### Spatial Intent OS UI Overdrive & Interactive Motion
- Upgraded visual design tokens (`#F4F5F7` architectural canvas, `#0B0F19` obsidian ink, `#2563EB` cobalt, `#F59E0B` amber gates, `#10B981` emerald verification), self-hosted `Cabinet Grotesk` + `JetBrains Mono` typography (`app/static/fonts/`), layered specular hardware surfaces, cursor-parallax isometric dot-matrix grid, and subtle 3% SVG noise grain across landing, auth, studio, and ledger templates.
- Vendored self-hosted `motion@12.23.24` ESM (`app/static/vendor/motion.mjs`) and authored `app/static/spatial-motion.mjs` with custom spring presets and `prefers-reduced-motion` static fallbacks.
- Replaced the static landing flowchart preview with an interactive playable `workflow_graph // live_preview` Bezier simulator (`Replay Execution` + clickable `Approve Mutation`), masked word-by-word hero typography reveal, magnetic shimmer primary CTA, and 3D perspective Bento cards with cursor spotlight.
- Added tactile Studio choreography: starter-card corner brackets with shared-element fly-in morph to the chat composer, live header/composer equalizer telemetry bars, spring-animated inspector tab pill, staggered Bezier flowchart node cascades, `Hold 0.8s to Approve` ring progress button for `consequential` mutations, and audit badge bounce highlighting fresh hash-chained events.

### Production Hardening, Per-User Data Isolation & Dynamic Evaluation
- Implemented composite `(owner_actor, <pk>)` SQLite tenant isolation across all 7 demo tables (`demo_payments`, `demo_refunds`, `demo_customers`, `demo_products`, `demo_orders`, `demo_invoices`, `demo_reports`), runs, threads, approvals, and audit trails via `require_resource_access`.
- Upgraded authentication security: `scrypt$131072$` password hashing with transparent legacy rehash, `bf_csrf` double-submit CSRF verification on cookie-authenticated mutations, and login rate limiting (`429`).
- Added dynamic starter prompts (`GET /api/starters`) grounded in live workspace state and refreshed automatically on run completion and workspace reset.
- Added offline 42-case evaluation harness (`tests/eval_intents.json` + `tests/test_eval.py`) verifying intent classification, shortest-path graph routing, clarification triggers, RBAC scope enforcement, browser-connector gating, and anti-bypass safety refusals.

## [2.0.0] - 2026-12-06

### WebIntentOS Architecture & Multi-Table Action Engine
- Upgraded `DemoAppStore` to 7 deterministic SQLite tables (`payments`, `refunds` with unique `idempotency_key`, `customers`, `products`, `orders`, `invoices`, `reports`).
- Expanded `ActionRegistry` to 18+ scoped actions with weighted Dijkstra shortest-path planning (`PathExplanation`), risk-tiered approval previews, real database `state_diff` capture, postcondition checks, and fault-injection/recovery ladder (`/retry`, `/alternate`).
- Added structured `IntentFrame` parsing and multi-mode `ClarificationRequest` (`entity`, `parameter`, `ambiguity`, `site`).
- Added SHA-256 hash-chained `audit_events` with integrity verification (`GET /api/audit/verify`) and JSON/CSV export (`GET /api/runs/{run_id}/audit/export`).
- Redesigned Studio header navigation (Environment & Account popovers, status-filtered & auto-archived Recent Runs rail, dismissible notice banner) and added `ENABLE_BROWSER_CONNECTOR` toggle.
