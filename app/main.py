from __future__ import annotations

import csv
import hmac
import io
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from app.action_registry import ActionRegistry
from app.browser_adapter import BrowserAdapter, BrowserUse109Adapter
from app.chat_service import ChatService
from app.config import Settings
from app.db import Database
from app.demo_app import DemoAppStore
from app.models import (
    ApprovalDecisionRequest,
    ChatMessageRequest,
    OutputFormat,
    PlanRequest,
    WorkflowPlan,
)
from app.orchestrator import RunOrchestrator
from app.planner import WorkflowPlanner
from app.security import (
    AuthContext,
    LoginRateLimiter,
    is_isolated_actor,
    require_can_run,
    require_is_owner,
    require_resource_access,
    resolve_auth_context,
    workspace_scope_for_auth,
)
from app.settings_store import (
    SettingsUpdateRequest,
    apply_settings_update,
    build_masked_settings_view,
    run_readiness_check,
)

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent


def get_auth(request: Request) -> AuthContext:
    cfg: Settings = request.app.state.settings
    db: Database = request.app.state.db
    return resolve_auth_context(request, cfg, db=db)


AuthDep = Annotated[AuthContext, Depends(get_auth)]


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=6, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=180)
    password: str = Field(..., min_length=1, max_length=200)


def create_app(
    settings: Settings | None = None,
    db: Database | None = None,
    adapter: BrowserAdapter | None = None,
    env_file: Path | None = None,
) -> FastAPI:
    cfg = settings or Settings.from_env()
    resolved_env_file = env_file or (PROJECT_ROOT / ".env")
    example_env_file = PROJECT_ROOT / ".env.example"
    database = db or Database(cfg.db_file, secrets=cfg.known_secret_values())
    owns_db = db is None
    demo_store = DemoAppStore(database)
    action_registry = ActionRegistry(demo_store)
    planner = WorkflowPlanner(cfg, action_registry=action_registry)
    browser_adapter = adapter or BrowserUse109Adapter(cfg)
    orchestrator = RunOrchestrator(cfg, database, planner, browser_adapter, action_registry=action_registry)
    chat_service = ChatService(cfg, database, orchestrator)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            if owns_db:
                database.close()

    app = FastAPI(title="Prompt-to-Browser Workflow", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:3000",
            "http://localhost:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.settings = cfg
    app.state.db = database
    app.state.demo_store = demo_store
    app.state.action_registry = action_registry
    app.state.orchestrator = orchestrator
    app.state.chat_service = chat_service

    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
    templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
    login_limiter = LoginRateLimiter(max_attempts=6, window_seconds=300)

    def _is_secure_cookie_request(request: Request) -> bool:
        proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").lower()
        host = (request.url.hostname or "").lower()
        return proto == "https" and host not in ("localhost", "127.0.0.1", "::1", "testserver")

    @app.middleware("http")
    async def csrf_double_submit_middleware(request: Request, call_next: Any) -> Any:
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            auth_header = request.headers.get("authorization", "")
            has_bearer = auth_header.lower().startswith("bearer ") or bool(request.headers.get("x-api-token"))
            has_session_cookie = bool(request.cookies.get("bf_session"))
            exempt_paths = ("/api/auth/login", "/api/auth/register")
            if has_session_cookie and not has_bearer and request.url.path not in exempt_paths:
                cookie_csrf = request.cookies.get("bf_csrf", "")
                header_csrf = request.headers.get("x-csrf-token", "")
                if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
                    return JSONResponse({"detail": "CSRF validation failed."}, status_code=403)
        return await call_next(request)

    def _current_session_user(request: Request) -> dict[str, Any] | None:
        token = ""
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
        elif request.cookies.get("bf_session"):
            token = request.cookies.get("bf_session", "").strip()
        return database.get_user_by_session(token) if token else None

    @app.get("/", response_class=HTMLResponse)
    async def landing(request: Request) -> HTMLResponse:
        cur_cfg: Settings = app.state.settings
        provider, model = cur_cfg.resolved_provider()
        runs = database.list_runs(limit=25)
        actions = action_registry.list_actions()
        return templates.TemplateResponse(
            request,
            "landing.html",
            {
                "settings": cur_cfg,
                "provider": provider or "none",
                "model": model or "heuristic-only",
                "has_credentials": cur_cfg.has_model_credentials(),
                "current_user": _current_session_user(request),
                "runs_count": len(runs),
                "actions_count": len(actions),
            },
        )

    @app.get("/studio", response_model=None)
    async def studio(request: Request) -> HTMLResponse | RedirectResponse:
        current_user = _current_session_user(request)
        if current_user is None:
            return RedirectResponse(url="/login?next=/studio", status_code=302)
        cur_cfg: Settings = app.state.settings
        provider, model = cur_cfg.resolved_provider()
        runs = database.list_runs(limit=25)
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "settings": cur_cfg,
                "provider": provider or "none",
                "model": model or "heuristic-only",
                "has_credentials": cur_cfg.has_model_credentials(),
                "data_disclosure": cur_cfg.data_disclosure(),
                "output_formats": [f.value for f in OutputFormat],
                "initial_runs_count": len(runs),
                "current_user": current_user,
            },
        )

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"current_user": _current_session_user(request)},
        )

    @app.get("/register", response_class=HTMLResponse)
    async def register_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "register.html",
            {"current_user": _current_session_user(request)},
        )

    @app.post("/api/auth/register")
    async def auth_register(request: Request, payload: RegisterRequest) -> JSONResponse:
        try:
            user = database.create_user(
                full_name=payload.full_name,
                email=payload.email,
                password=payload.password,
                role="owner",
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        token = database.create_session(user["user_id"])
        csrf_tok = secrets.token_urlsafe(24)
        secure_flag = _is_secure_cookie_request(request)
        resp = JSONResponse({"user": user, "token": token})
        resp.set_cookie(
            "bf_session", token, httponly=True, samesite="lax", secure=secure_flag, max_age=60 * 60 * 24 * 7
        )
        resp.set_cookie(
            "bf_csrf", csrf_tok, httponly=False, samesite="lax", secure=secure_flag, max_age=60 * 60 * 24 * 7
        )
        return resp

    @app.post("/api/auth/login")
    async def auth_login(request: Request, payload: LoginRequest) -> JSONResponse:
        client_host = request.client.host if request.client else "unknown"
        rate_key = f"{client_host}:{payload.email.strip().lower()}"
        allowed, retry_after = login_limiter.check_allowed(rate_key)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Too many failed login attempts. Please wait before trying again.",
                headers={"Retry-After": str(retry_after)},
            )
        user = database.authenticate_user(payload.email, payload.password)
        if not user:
            login_limiter.record_failure(rate_key)
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        login_limiter.reset(rate_key)
        token = database.create_session(user["user_id"])
        csrf_tok = secrets.token_urlsafe(24)
        secure_flag = _is_secure_cookie_request(request)
        resp = JSONResponse({"user": user, "token": token})
        resp.set_cookie(
            "bf_session", token, httponly=True, samesite="lax", secure=secure_flag, max_age=60 * 60 * 24 * 7
        )
        resp.set_cookie(
            "bf_csrf", csrf_tok, httponly=False, samesite="lax", secure=secure_flag, max_age=60 * 60 * 24 * 7
        )
        return resp

    @app.post("/api/auth/logout")
    async def auth_logout(request: Request) -> JSONResponse:
        token = ""
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
        elif request.cookies.get("bf_session"):
            token = request.cookies.get("bf_session", "").strip()
        if token:
            database.delete_session(token)
        resp = JSONResponse({"ok": True})
        resp.delete_cookie("bf_session")
        resp.delete_cookie("bf_csrf")
        return resp

    @app.get("/api/auth/me")
    async def auth_me(request: Request) -> dict[str, Any]:
        return {"user": _current_session_user(request)}

    @app.get("/api/config")
    async def get_config(auth: AuthDep) -> dict[str, Any]:
        cur_cfg: Settings = app.state.settings
        provider, model = cur_cfg.resolved_provider()
        return {
            "actor": auth.actor,
            "role": auth.role.value,
            "auth_mode": cur_cfg.auth_mode,
            "provider": provider,
            "model": model,
            "has_model_credentials": cur_cfg.has_model_credentials(),
            "browser_mode": cur_cfg.browser_mode,
            "enable_browser_connector": cur_cfg.enable_browser_connector,
            "data_disclosure": cur_cfg.data_disclosure(),
            "limits": {
                "max_workflow_steps": cur_cfg.max_workflow_steps,
                "max_browser_steps_per_step": cur_cfg.max_browser_steps_per_step,
                "step_timeout_seconds": cur_cfg.step_timeout_seconds,
                "run_timeout_seconds": cur_cfg.run_timeout_seconds,
            },
        }

    @app.get("/api/settings")
    async def get_settings(auth: AuthDep) -> dict[str, Any]:
        require_is_owner(auth)
        cur_cfg: Settings = app.state.settings
        return build_masked_settings_view(cur_cfg, resolved_env_file)

    @app.put("/api/settings")
    async def update_settings(payload: SettingsUpdateRequest, auth: AuthDep) -> dict[str, Any]:
        require_is_owner(auth)
        try:
            cur_cfg = app.state.settings
            new_cfg = apply_settings_update(
                payload,
                env_file=resolved_env_file,
                example_file=example_env_file,
                base_settings=cur_cfg,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

        app.state.settings = new_cfg
        planner.settings = new_cfg
        orchestrator.settings = new_cfg
        chat_service.settings = new_cfg
        if hasattr(browser_adapter, "settings"):
            browser_adapter.settings = new_cfg
        database.update_secrets(new_cfg.known_secret_values())
        return build_masked_settings_view(new_cfg, resolved_env_file)

    @app.post("/api/settings/test")
    async def test_settings_readiness(auth: AuthDep) -> dict[str, Any]:
        require_is_owner(auth)
        cur_cfg: Settings = app.state.settings
        return run_readiness_check(cur_cfg)

    @app.post("/api/plans")
    async def create_plan(payload: PlanRequest, auth: AuthDep) -> dict[str, Any]:
        try:
            run, warnings = await orchestrator.create_plan_run(payload, auth)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {
            "run": run.model_dump(mode="json"),
            "warnings": warnings,
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run.run_id)],
        }

    @app.put("/api/runs/{run_id}/plan")
    async def update_plan(run_id: str, edited_plan: WorkflowPlan, auth: AuthDep) -> dict[str, Any]:
        try:
            run = orchestrator.update_plan(run_id, edited_plan, auth)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {
            "run": run.model_dump(mode="json"),
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run_id)],
        }

    @app.post("/api/runs/{run_id}/approve-plan")
    async def approve_plan(run_id: str, auth: AuthDep) -> dict[str, Any]:
        try:
            run = orchestrator.approve_plan(run_id, auth)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {
            "run": run.model_dump(mode="json"),
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run_id)],
        }

    @app.post("/api/runs/{run_id}/reject-plan")
    async def reject_plan(
        run_id: str,
        auth: AuthDep,
        body: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        reason = (body or {}).get("reason")
        try:
            run = orchestrator.reject_plan(run_id, auth, reason=reason)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {
            "run": run.model_dump(mode="json"),
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run_id)],
        }

    @app.post("/api/runs/{run_id}/start")
    async def start_run(
        run_id: str,
        auth: AuthDep,
        wait: bool = Query(default=False),
    ) -> dict[str, Any]:
        try:
            run = await orchestrator.start_run(run_id, auth, background=not wait)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {
            "run": run.model_dump(mode="json"),
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run_id)],
        }

    @app.post("/api/runs/{run_id}/cancel")
    async def cancel_run(run_id: str, auth: AuthDep) -> dict[str, Any]:
        try:
            run = await orchestrator.cancel_run(run_id, auth)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        return {
            "run": run.model_dump(mode="json"),
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run_id)],
        }

    @app.post("/api/runs/{run_id}/approvals/{approval_id}")
    async def decide_approval(
        run_id: str,
        approval_id: str,
        payload: ApprovalDecisionRequest,
        auth: AuthDep,
    ) -> dict[str, Any]:
        try:
            run = orchestrator.decide_approval(run_id, approval_id, payload, auth)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {
            "run": run.model_dump(mode="json"),
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run_id)],
        }

    @app.post("/api/runs/{run_id}/steps/{step_id}/retry")
    async def retry_failed_step(run_id: str, step_id: str, auth: AuthDep) -> dict[str, Any]:
        try:
            run = await orchestrator.retry_step(run_id, step_id, auth, use_alternative=False)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {
            "run": run.model_dump(mode="json"),
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run_id)],
        }

    @app.post("/api/runs/{run_id}/steps/{step_id}/alternate")
    async def alternate_failed_step(run_id: str, step_id: str, auth: AuthDep) -> dict[str, Any]:
        try:
            run = await orchestrator.retry_step(run_id, step_id, auth, use_alternative=True)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {
            "run": run.model_dump(mode="json"),
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run_id)],
        }

    @app.get("/api/runs")
    async def list_runs(
        auth: AuthDep,
        limit: int = Query(default=30, ge=1, le=200),
        status: str | None = Query(default=None),
        include_archived: bool = Query(default=False),
    ) -> dict[str, Any]:
        actor_filter = auth.actor if is_isolated_actor(auth) else None
        runs = database.list_runs(limit=limit, status=status, include_archived=include_archived, actor=actor_filter)
        return {"runs": [r.model_dump(mode="json") for r in runs]}

    @app.get("/api/runs/{run_id}")
    async def get_run(
        run_id: str,
        auth: AuthDep,
        record_view: bool = Query(default=False),
    ) -> dict[str, Any]:
        run = database.get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found.")
        try:
            require_resource_access(run.created_by, auth)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from None
        if record_view:
            orchestrator.record_view(run_id, auth)
        events = database.get_audit_events(run_id)
        return {
            "run": run.model_dump(mode="json"),
            "audit_events": [e.model_dump(mode="json") for e in events],
        }

    @app.get("/api/runs/{run_id}/audit")
    async def get_audit(run_id: str, auth: AuthDep) -> dict[str, Any]:
        run = database.get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found.")
        try:
            require_resource_access(run.created_by, auth)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from None
        return {
            "run_id": run_id,
            "audit_events": [e.model_dump(mode="json") for e in database.get_audit_events(run_id)],
        }

    @app.get("/api/audit/verify")
    async def verify_audit(auth: AuthDep, run_id: str | None = Query(default=None)) -> dict[str, Any]:
        if run_id:
            run = database.get_run(run_id)
            if not run:
                raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found.")
            try:
                require_resource_access(run.created_by, auth)
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from None
        return database.verify_audit_chain(run_id=run_id)

    @app.get("/api/runs/{run_id}/audit/export")
    async def export_run_audit(
        run_id: str,
        auth: AuthDep,
        format: str = Query(default="json"),
    ) -> Response:
        run = database.get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found.")
        try:
            require_resource_access(run.created_by, auth)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from None
        events = database.get_audit_events(run_id)
        fmt = format.strip().lower()
        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(
                [
                    "id",
                    "run_id",
                    "timestamp",
                    "actor",
                    "role",
                    "acting_role",
                    "event_type",
                    "step_id",
                    "message",
                    "plan_version",
                    "latency_ms",
                    "prev_hash",
                    "event_hash",
                    "state_diff",
                    "details",
                ]
            )
            for ev in events:
                writer.writerow(
                    [
                        ev.id,
                        ev.run_id,
                        ev.timestamp,
                        ev.actor,
                        ev.role,
                        ev.acting_role or ev.role,
                        ev.event_type,
                        ev.step_id or "",
                        ev.message,
                        ev.plan_version,
                        ev.latency_ms if ev.latency_ms is not None else "",
                        ev.prev_hash,
                        ev.event_hash,
                        json.dumps(ev.state_diff),
                        json.dumps(ev.details),
                    ]
                )
            return Response(
                content=buf.getvalue(),
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="audit_{run_id}.csv"'},
            )
        payload = json.dumps(
            {
                "run_id": run_id,
                "integrity": database.verify_audit_chain(run_id=run_id),
                "audit_events": [e.model_dump(mode="json") for e in events],
            },
            indent=2,
        )
        return Response(
            content=payload,
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="audit_{run_id}.json"'},
        )

    @app.get("/api/chat/threads")
    async def list_chat_threads(
        auth: AuthDep,
        limit: int = Query(default=40, ge=1, le=200),
    ) -> dict[str, Any]:
        actor_filter = auth.actor if is_isolated_actor(auth) else None
        threads = database.list_chat_threads(limit=limit, actor=actor_filter)
        return {"threads": [t.model_dump(mode="json") for t in threads]}

    @app.post("/api/chat/threads")
    async def create_chat_thread(
        auth: AuthDep,
        body: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        title = (body or {}).get("title") or "New Workflow Chat"
        thread = chat_service.create_thread(auth, title=title)
        return chat_service.get_thread_bundle(thread.thread_id, auth)

    @app.get("/api/chat/threads/{thread_id}")
    async def get_chat_thread(thread_id: str, auth: AuthDep) -> dict[str, Any]:
        try:
            return chat_service.get_thread_bundle(thread_id, auth)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from None
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None

    @app.post("/api/chat/threads/{thread_id}/messages")
    async def post_chat_message(
        thread_id: str,
        payload: ChatMessageRequest,
        auth: AuthDep,
    ) -> dict[str, Any]:
        try:
            return await chat_service.send_message(thread_id, payload, auth)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from None
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/demo", response_class=HTMLResponse)
    async def demo_dashboard(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "demo.html", {})

    @app.get("/api/actions")
    async def list_registered_actions(_auth: AuthDep) -> dict[str, Any]:
        return {"actions": action_registry.list_actions()}

    @app.get("/api/starters")
    async def list_dynamic_starters(auth: AuthDep) -> dict[str, Any]:
        cur_cfg: Settings = app.state.settings
        scope = workspace_scope_for_auth(auth)
        return {
            "starters": action_registry.build_dynamic_starters(
                owner_actor=scope,
                enable_browser_connector=cur_cfg.enable_browser_connector,
            )
        }

    @app.get("/api/demo/state")
    async def get_demo_state(auth: AuthDep) -> dict[str, Any]:
        scope = workspace_scope_for_auth(auth)
        return {
            "payments": demo_store.list_payments(owner_actor=scope),
            "reports": demo_store.list_reports(owner_actor=scope),
            "customers": demo_store.list_customers(owner_actor=scope),
            "products": demo_store.list_products(),
            "orders": demo_store.list_orders(owner_actor=scope),
            "invoices": demo_store.list_invoices(owner_actor=scope),
            "refunds": demo_store.list_refunds(owner_actor=scope),
            "fault_config": demo_store.get_fault_config(owner_actor=scope),
            "workspace_scope": scope,
        }

    @app.post("/api/demo/reset")
    async def reset_demo_state(auth: AuthDep) -> dict[str, Any]:
        require_can_run(auth)
        scope = workspace_scope_for_auth(auth)
        demo_store.reset(owner_actor=scope)
        return await get_demo_state(auth)

    @app.post("/api/demo/faults")
    async def set_demo_faults(body: dict[str, Any], auth: AuthDep) -> dict[str, Any]:
        require_is_owner(auth)
        scope = workspace_scope_for_auth(auth)
        fault_type = body.get("fault_type")
        target_action = body.get("target_action")
        try:
            fail_next_n = int(body.get("fail_next_n", body.get("remaining_calls", 0)))
            cfg_out = demo_store.set_fault(
                str(fault_type) if fault_type else None,
                fail_next_n,
                target_action=str(target_action) if target_action else None,
                owner_actor=scope,
            )
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {"fault_config": cfg_out}

    @app.post("/api/demo/payments")
    async def create_demo_payment(body: dict[str, Any], auth: AuthDep) -> dict[str, Any]:
        require_can_run(auth)
        scope = workspace_scope_for_auth(auth)
        customer = str(body.get("customer") or "").strip()
        if not customer:
            raise HTTPException(status_code=400, detail="customer is required.")
        try:
            amount = float(body.get("amount_usd") or 0)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="amount_usd must be numeric.") from None
        payment = demo_store.create_payment(
            customer=customer,
            amount_usd=amount,
            status=str(body.get("status") or "failed"),
            billing_month=str(body.get("billing_month") or "current_month"),
            payment_method=str(body.get("payment_method") or "visa_0000"),
            error_code=body.get("error_code"),
            failure_reason=body.get("failure_reason"),
            payment_id=body.get("payment_id"),
            owner_actor=scope,
        )
        return {"payment": payment}

    return app


app = create_app()
