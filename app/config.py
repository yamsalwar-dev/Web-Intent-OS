from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

load_dotenv(override=False)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
        return max(minimum, value)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    llm_provider: str = "auto"
    llm_model: str = ""
    openai_api_key: str = ""
    openai_base_url: str = ""
    anthropic_api_key: str = ""
    google_api_key: str = ""
    gemini_api_key: str = ""
    browser_use_api_key: str = ""

    browser_mode: Literal["local_chromium", "local_chrome_attach"] = "local_chromium"
    browser_headless: bool = True
    browser_executable_path: str = ""
    anonymized_telemetry: bool = False

    planner_mode: Literal["auto", "llm", "heuristic"] = "auto"

    max_workflow_steps: int = 8
    max_browser_steps_per_step: int = 12
    step_timeout_seconds: int = 120
    run_timeout_seconds: int = 480

    database_path: str = "data/workflow_app.db"

    auth_mode: Literal["local_owner", "token_roles"] = "local_owner"
    default_local_role: Literal["owner", "operator", "viewer"] = "owner"
    app_owner_token: str = ""
    app_operator_token: str = ""
    app_viewer_token: str = ""

    allow_localhost_targets: bool = False
    enable_browser_connector: bool = True
    operator_refund_limit: float = 5000.0
    auto_approve_low_write: bool = True

    @classmethod
    def from_env(cls) -> Settings:
        browser_mode_raw = os.environ.get("BROWSER_MODE", "local_chromium").strip().lower()
        browser_mode: Literal["local_chromium", "local_chrome_attach"] = (
            "local_chrome_attach" if browser_mode_raw == "local_chrome_attach" else "local_chromium"
        )
        planner_raw = os.environ.get("PLANNER_MODE", "auto").strip().lower()
        planner_mode: Literal["auto", "llm", "heuristic"] = (
            planner_raw if planner_raw in ("auto", "llm", "heuristic") else "auto"  # type: ignore[assignment]
        )
        auth_raw = os.environ.get("AUTH_MODE", "local_owner").strip().lower()
        auth_mode: Literal["local_owner", "token_roles"] = "token_roles" if auth_raw == "token_roles" else "local_owner"
        role_raw = os.environ.get("DEFAULT_LOCAL_ROLE", "owner").strip().lower()
        default_local_role: Literal["owner", "operator", "viewer"] = (
            role_raw if role_raw in ("owner", "operator", "viewer") else "owner"  # type: ignore[assignment]
        )

        try:
            op_limit = max(0.0, float(os.environ.get("OPERATOR_REFUND_LIMIT", "5000")))
        except ValueError:
            op_limit = 5000.0

        return cls(
            llm_provider=os.environ.get("LLM_PROVIDER", "auto").strip().lower() or "auto",
            llm_model=os.environ.get("LLM_MODEL", "").strip(),
            openai_api_key=os.environ.get("OPENAI_API_KEY", "").strip(),
            openai_base_url=os.environ.get("OPENAI_BASE_URL", "").strip(),
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", "").strip(),
            google_api_key=os.environ.get("GOOGLE_API_KEY", "").strip(),
            gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
            browser_use_api_key=os.environ.get("BROWSER_USE_API_KEY", "").strip(),
            browser_mode=browser_mode,
            browser_headless=_env_bool("BROWSER_HEADLESS", True),
            browser_executable_path=os.environ.get("BROWSER_EXECUTABLE_PATH", "").strip(),
            anonymized_telemetry=_env_bool("ANONYMIZED_TELEMETRY", False),
            planner_mode=planner_mode,
            max_workflow_steps=_env_int("MAX_WORKFLOW_STEPS", 8, minimum=1),
            max_browser_steps_per_step=_env_int("MAX_BROWSER_STEPS_PER_STEP", 12, minimum=1),
            step_timeout_seconds=_env_int("STEP_TIMEOUT_SECONDS", 120, minimum=10),
            run_timeout_seconds=_env_int("RUN_TIMEOUT_SECONDS", 480, minimum=30),
            database_path=os.environ.get("DATABASE_PATH", "data/workflow_app.db").strip() or "data/workflow_app.db",
            auth_mode=auth_mode,
            default_local_role=default_local_role,
            app_owner_token=os.environ.get("APP_OWNER_TOKEN", "").strip(),
            app_operator_token=os.environ.get("APP_OPERATOR_TOKEN", "").strip(),
            app_viewer_token=os.environ.get("APP_VIEWER_TOKEN", "").strip(),
            allow_localhost_targets=_env_bool("ALLOW_LOCALHOST_TARGETS", False),
            enable_browser_connector=_env_bool("ENABLE_BROWSER_CONNECTOR", True),
            operator_refund_limit=op_limit,
            auto_approve_low_write=_env_bool("AUTO_APPROVE_LOW_WRITE", True),
        )

    def resolved_provider(self) -> tuple[str | None, str | None]:
        """Return (provider, model_name) without exposing any API keys."""
        provider = self.llm_provider
        if provider == "auto":
            if self.openai_api_key or self.openai_base_url:
                provider = "openai"
            elif self.anthropic_api_key:
                provider = "anthropic"
            elif self.google_api_key or self.gemini_api_key:
                provider = "google"
            elif self.browser_use_api_key:
                provider = "browser-use"
            else:
                return None, None

        defaults = {
            "openai": "gpt-4o",
            "anthropic": "claude-sonnet-4-5",
            "google": "gemini-2.5-flash",
            "browser-use": "bu-4.0",
        }
        if provider not in defaults:
            return None, None
        return provider, (self.llm_model or defaults[provider])

    def has_model_credentials(self) -> bool:
        provider, _ = self.resolved_provider()
        if provider == "openai":
            return bool(self.openai_api_key or self.openai_base_url)
        if provider == "anthropic":
            return bool(self.anthropic_api_key)
        if provider == "google":
            return bool(self.google_api_key or self.gemini_api_key)
        if provider == "browser-use":
            return bool(self.browser_use_api_key)
        return False

    def known_secret_values(self) -> list[str]:
        """Return configured secret strings so the redactor can scrub them everywhere."""
        candidates = [
            self.openai_api_key,
            self.anthropic_api_key,
            self.google_api_key,
            self.gemini_api_key,
            self.browser_use_api_key,
            self.app_owner_token,
            self.app_operator_token,
            self.app_viewer_token,
        ]
        return [c for c in candidates if c and len(c) >= 6]

    def data_disclosure(self) -> str:
        provider, model = self.resolved_provider()
        if not provider:
            return (
                "Browser execution runs locally on this machine. No external LLM provider is "
                "configured yet; planning uses local heuristics until a provider key is set."
            )
        endpoint = f" via {self.openai_base_url}" if (provider == "openai" and self.openai_base_url) else ""
        return (
            f"Browser execution runs locally ({self.browser_mode}). Task prompts, plan steps, "
            f"and page observations (accessibility/text/screenshots needed by the agent) are sent "
            f"to configured model provider '{provider}' ({model}){endpoint}. Provider API keys "
            f"remain in environment variables only."
        )

    @property
    def db_file(self) -> Path:
        return Path(self.database_path)
