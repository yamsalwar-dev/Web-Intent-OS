# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Operations analysts, builders, and power users automating multi-step browser tasks and internal application state changes through natural language instead of manual clicking.

## Product Purpose

BrowserFlow Studio (WebIntentOS) turns natural-language user goals into shortest-path, inspectable workflows combining internal App Actions and sandboxed browser execution, enforcing role scopes, human approval gates, real state verification, and a tamper-evident audit trail.

## Positioning

Unlike opaque chat overlays or blind browser scripts, every workflow extracts structured intent frames, selects the shortest valid action chain with cost explanations, enforces per-action scopes and human sign-off, verifies before/after SQLite diffs, and records hash-chained evidence.

## Operating Context

Full-bleed 3-pane studio (`Conversations & Runs` rail, `Conversational Intent Chat`, and `Workflow / Results / App State / Audit` inspector) paired with a 7-table SQLite Business App State store (`/demo`) and strict per-user workspace isolation. Runs locally via FastAPI (`run.bat` / `uvicorn`) and `browser-use`.

## Capabilities and Constraints

- Must preserve `"BrowserFlow Studio"` heading/title and all API/DOM bindings across `/`, `/login`, `/register`, `/studio`, and `/demo`.
- Local `.env` credentials management via slide-over Owner Settings drawer; secrets pass through `redact_text` / `redact_data` and never persist to SQLite or audit logs.
- User accounts use salted `scrypt$131072$` password hashing, `HttpOnly` sessions, `bf_csrf` double-submit CSRF tokens, login throttling, and `token_roles` RBAC authentication.
- No standalone theme-customizer drawer or bypass mechanisms.

## Brand Commitments

- Visual world pinned by user: Spatial Intent OS — high-contrast architectural drafting canvas (`#F4F5F7`) with cursor-parallax isometric dot-matrix grid, 3% subtle SVG noise grain, crisp layered surfaces (`inset 0 1px 0 rgba(255,255,255,0.92)`), deep obsidian ink (`#0B0F19`), electric cobalt (`#2563EB`), amber approval gates (`#F59E0B`), emerald verification (`#10B981`), `Cabinet Grotesk` / `Public Sans` typography, and `JetBrains Mono` live telemetry.
- Motion choreography powered by `Motion` (self-hosted ESM + spring presets `300/25` and `120/18`) with complete `prefers-reduced-motion` static fallbacks.
