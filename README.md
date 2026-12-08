# Prompt-to-Browser Workflow App

A lightweight FastAPI + SQLite + Browser Use (`1.0.9`) web application that converts natural-language browser tasks into validated, inspectable workflow plans, executes them locally in a real browser with per-action safety gates, verifies collected evidence, and records an append-only audit trail.

## Architecture

- `app/config.py`: Environment-based configuration (`Settings`), model provider resolution, and data disclosure summary.
- `app/models.py`: Typed Pydantic models for workflow plans, steps, verification rules, run states, approvals, and audit events.
- `app/security.py`: Secret redaction, URL/SSRF validation, domain allowlist matching, and role-based access control (`owner`, `operator`, `viewer`).
- `app/planner.py`: Dynamic planner supporting configured LLM providers (`OpenAI`, `Anthropic`, `Google Gemini`, `Browser Use`) with heuristic fallback and clarifying-question detection.
- `app/validator.py`: Validates plans before saving or running (schema, step limits, domain policy, bypass prevention, consequential-action approval flags).
- `app/browser_adapter.py`: `BrowserUse109Adapter` wrapping pinned `browser-use==1.0.9` (`Browser('chromium', keep_alive=True, allowed_domains=...)` and `Agent(..., output_model_schema=...)`).
- `app/verifier.py`: Step-level and workflow-level verification (checks required evidence, allowed source URLs, uncertainties, and prevents fabricating missing results).
- `app/db.py`: SQLite persistence (`runs`, `run_steps`, `approvals`, `audit_events` with append-only audit API and secret redaction).
- `app/orchestrator.py`: Background run lifecycle (`draft`, `awaiting_approval`, `running`, `succeeded`, `partially_succeeded`, `failed`, `cancelled`), per-action approval gates, and cancellation.
- `app/main.py`, `app/templates/`, `app/static/`: FastAPI endpoints and server-rendered HTML + vanilla JS UI.

## Setup

Requires Python `3.11+` (tested with Python `3.12`) and a local Chromium-family browser (Google Chrome, Chromium, Microsoft Edge, or Playwright Chromium).

```powershell
# 1. Create virtual environment and install pinned dependencies
uv venv --python 3.12
uv pip install -e . --group dev

# Or install directly with pip
python -m venv .venv
.venv\Scripts\activate
pip install browser-use==1.0.9 fastapi==0.165.2 uvicorn==0.55.0 jinja2==3.1.6 pydantic==2.14.3 python-dotenv==1.2.4 python-multipart==0.0.34 httpx==0.29.0

# 2. Configure environment variables
copy .env.example .env
# Edit .env and add ONE model provider key (e.g., OPENAI_API_KEY, ANTHROPIC_API_KEY, GOOGLE_API_KEY, or BROWSER_USE_API_KEY)
```

### Local Browser Setup

By default, `BROWSER_MODE=local_chromium` uses `browser-use` 1.0.9's `Browser('chromium', keep_alive=True, ...)`, which auto-detects installed Google Chrome, Chromium, or Microsoft Edge on your machine and launches an isolated temporary profile.

If no browser is installed on the machine, install Playwright's Chromium binary:

```powershell
.venv\Scripts\browser-use install
```

Or set `BROWSER_EXECUTABLE_PATH` in `.env` to a specific browser binary.

## Running the App

Double-click or run [`run.bat`](run.bat) on Windows (it bootstraps `.env` from `.env.example` if missing, opens `http://127.0.0.1:8000`, and starts the server):

```powershell
.\run.bat
```

Or run `uvicorn` directly:

```powershell
.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser.

## Environment Variables

See [`.env.example`](.env.example) for all options:

- **Model provider**: `LLM_PROVIDER` (`auto`, `openai`, `anthropic`, `google`, `browser-use`), `LLM_MODEL`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY` / `GEMINI_API_KEY`, `BROWSER_USE_API_KEY`.
- **Browser**: `BROWSER_MODE` (`local_chromium` or `local_chrome_attach`), `BROWSER_HEADLESS` (`true`/`false`), `BROWSER_EXECUTABLE_PATH`, `ANONYMIZED_TELEMETRY` (`false` by default).
- **Limits**: `MAX_WORKFLOW_STEPS` (default `8`), `MAX_BROWSER_STEPS_PER_STEP` (default `12`), `STEP_TIMEOUT_SECONDS` (default `120`), `RUN_TIMEOUT_SECONDS` (default `480`).
- **Auth & Roles**:
  - `AUTH_MODE=local_owner` (default): single-user local mode with `DEFAULT_LOCAL_ROLE=owner` (or `viewer` / `operator`).
  - `AUTH_MODE=token_roles`: requires `Authorization: Bearer <token>` matching `APP_OWNER_TOKEN`, `APP_OPERATOR_TOKEN`, or `APP_VIEWER_TOKEN`.

## Safety & Known Limitations

- **Single-user local mode limits**: `AUTH_MODE=local_owner` is intended for trusted single-user localhost use. For multi-user or shared environments, enable `AUTH_MODE=token_roles` and run behind TLS/reverse proxy.
- **External model data disclosure**: While browser execution is local, task prompts, step instructions, and page observations collected by Browser Use are sent to your configured LLM provider.
- **Browser Use 1.0 domain guard scope**: `Browser(allowed_domains=...)` intercepts main-frame document navigations via CDP Fetch and sweeps tabs after each step, while `app/security.py` blocks private/loopback/metadata/non-HTTP(S) URLs at planning and verification time. However, Browser Use's own documentation notes its domain guard is for an aligned model, not a kernel/network sandbox (page subresources or Python execution are not firewall-isolated).
- **Audit log**: Events are append-only through application APIs and scrubbed for secrets, but stored in local SQLite (not cryptographically tamper-proof against direct file edits).
- **No CAPTCHA/paywall bypass**: Tasks requesting CAPTCHA solving, paywall circumvention, or stealth evasion are rejected; if encountered at runtime, the agent is instructed to stop and report the block.

## Running Tests & Checks

Normal test suite (offline, no live model calls or public browsing):

```powershell
.venv\Scripts\pytest -v
.venv\Scripts\ruff check app tests
.venv\Scripts\mypy app
```

### Opt-in Local Browser Smoke Test

Requires an LLM API key configured in your environment and a local Chromium/Chrome/Edge browser:

```powershell
$env:RUN_BROWSER_SMOKE="1"
.venv\Scripts\pytest -v tests/test_smoke_local_browser.py
```
