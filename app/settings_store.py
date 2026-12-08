from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import Settings
from app.security import redact_text

SECRET_ENV_KEYS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
    "BROWSER_USE_API_KEY",
)


def mask_secret(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 6:
        return "••••"
    return f"{cleaned[:3]}••••{cleaned[-4:]}"


class SettingsUpdateRequest(BaseModel):
    llm_provider: Literal["auto", "openai", "anthropic", "google", "browser-use"] = "auto"
    llm_model: str = Field(default="", max_length=120)
    openai_base_url: str = Field(default="", max_length=300)

    # Optional secret updates: blank/None leaves existing key untouched unless listed in clear_keys
    openai_api_key: str | None = Field(default=None, max_length=500)
    anthropic_api_key: str | None = Field(default=None, max_length=500)
    google_api_key: str | None = Field(default=None, max_length=500)
    gemini_api_key: str | None = Field(default=None, max_length=500)
    browser_use_api_key: str | None = Field(default=None, max_length=500)
    clear_keys: list[str] = Field(default_factory=list)

    browser_mode: Literal["local_chromium", "local_chrome_attach"] = "local_chromium"
    browser_headless: bool = True
    browser_executable_path: str = Field(default="", max_length=500)
    planner_mode: Literal["auto", "llm", "heuristic"] = "auto"

    max_workflow_steps: int = Field(default=8, ge=1, le=25)
    max_browser_steps_per_step: int = Field(default=12, ge=1, le=50)
    step_timeout_seconds: int = Field(default=120, ge=10, le=900)
    run_timeout_seconds: int = Field(default=480, ge=30, le=3600)
    allow_localhost_targets: bool = False
    enable_browser_connector: bool = True
    auto_approve_low_write: bool = True
    operator_refund_limit: float = Field(default=5000.0, ge=0.0, le=1000000.0)
    anonymized_telemetry: bool = False


def _sanitize_env_value(value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ValueError("Environment values cannot contain newline characters.")
    return value.strip()


def _format_env_line(key: str, value: str) -> str:
    if any(ch in value for ch in (" ", "#", "'", '"')) and not (value.startswith('"') and value.endswith('"')):
        escaped = value.replace('"', '\\"')
        return f'{key}="{escaped}"'
    return f"{key}={value}"


def build_masked_settings_view(settings: Settings, env_file: Path) -> dict[str, Any]:
    provider, model = settings.resolved_provider()
    keys_status = {
        "OPENAI_API_KEY": {
            "configured": bool(settings.openai_api_key),
            "masked": mask_secret(settings.openai_api_key),
        },
        "ANTHROPIC_API_KEY": {
            "configured": bool(settings.anthropic_api_key),
            "masked": mask_secret(settings.anthropic_api_key),
        },
        "GOOGLE_API_KEY": {
            "configured": bool(settings.google_api_key),
            "masked": mask_secret(settings.google_api_key),
        },
        "GEMINI_API_KEY": {
            "configured": bool(settings.gemini_api_key),
            "masked": mask_secret(settings.gemini_api_key),
        },
        "BROWSER_USE_API_KEY": {
            "configured": bool(settings.browser_use_api_key),
            "masked": mask_secret(settings.browser_use_api_key),
        },
    }
    return {
        "env_file": str(env_file),
        "env_exists": env_file.exists(),
        "resolved_provider": provider,
        "resolved_model": model,
        "has_model_credentials": settings.has_model_credentials(),
        "data_disclosure": settings.data_disclosure(),
        "keys": keys_status,
        "values": {
            "llm_provider": settings.llm_provider,
            "llm_model": settings.llm_model,
            "openai_base_url": settings.openai_base_url,
            "browser_mode": settings.browser_mode,
            "browser_headless": settings.browser_headless,
            "browser_executable_path": settings.browser_executable_path,
            "planner_mode": settings.planner_mode,
            "max_workflow_steps": settings.max_workflow_steps,
            "max_browser_steps_per_step": settings.max_browser_steps_per_step,
            "step_timeout_seconds": settings.step_timeout_seconds,
            "run_timeout_seconds": settings.run_timeout_seconds,
            "allow_localhost_targets": settings.allow_localhost_targets,
            "enable_browser_connector": settings.enable_browser_connector,
            "auto_approve_low_write": settings.auto_approve_low_write,
            "operator_refund_limit": settings.operator_refund_limit,
            "anonymized_telemetry": settings.anonymized_telemetry,
        },
    }


def apply_settings_update(
    payload: SettingsUpdateRequest,
    *,
    env_file: Path,
    example_file: Path | None = None,
    base_settings: Settings | None = None,
) -> Settings:
    """Persist non-secret settings and updated API keys to .env and refresh os.environ."""
    updates: dict[str, str] = {
        "LLM_PROVIDER": _sanitize_env_value(payload.llm_provider),
        "LLM_MODEL": _sanitize_env_value(payload.llm_model),
        "OPENAI_BASE_URL": _sanitize_env_value(payload.openai_base_url),
        "BROWSER_MODE": _sanitize_env_value(payload.browser_mode),
        "BROWSER_HEADLESS": "true" if payload.browser_headless else "false",
        "BROWSER_EXECUTABLE_PATH": _sanitize_env_value(payload.browser_executable_path),
        "PLANNER_MODE": _sanitize_env_value(payload.planner_mode),
        "MAX_WORKFLOW_STEPS": str(payload.max_workflow_steps),
        "MAX_BROWSER_STEPS_PER_STEP": str(payload.max_browser_steps_per_step),
        "STEP_TIMEOUT_SECONDS": str(payload.step_timeout_seconds),
        "RUN_TIMEOUT_SECONDS": str(payload.run_timeout_seconds),
        "ALLOW_LOCALHOST_TARGETS": "true" if payload.allow_localhost_targets else "false",
        "ENABLE_BROWSER_CONNECTOR": "true" if payload.enable_browser_connector else "false",
        "AUTO_APPROVE_LOW_WRITE": "true" if payload.auto_approve_low_write else "false",
        "OPERATOR_REFUND_LIMIT": str(payload.operator_refund_limit),
        "ANONYMIZED_TELEMETRY": "true" if payload.anonymized_telemetry else "false",
    }

    secret_inputs = {
        "OPENAI_API_KEY": payload.openai_api_key,
        "ANTHROPIC_API_KEY": payload.anthropic_api_key,
        "GOOGLE_API_KEY": payload.google_api_key,
        "GEMINI_API_KEY": payload.gemini_api_key,
        "BROWSER_USE_API_KEY": payload.browser_use_api_key,
    }
    clear_set = {k.strip().upper() for k in payload.clear_keys if k.strip().upper() in SECRET_ENV_KEYS}

    for key, val in secret_inputs.items():
        if key in clear_set:
            updates[key] = ""
        elif val is not None and val.strip():
            updates[key] = _sanitize_env_value(val)

    # Read existing .env or .env.example template so comments and unrelated keys remain intact
    source_lines: list[str] = []
    if env_file.exists():
        source_lines = env_file.read_text(encoding="utf-8").splitlines()
    elif example_file and example_file.exists():
        source_lines = example_file.read_text(encoding="utf-8").splitlines()

    seen: set[str] = set()
    new_lines: list[str] = []
    for line in source_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        k, _, _ = line.partition("=")
        k_clean = k.strip()
        if k_clean in updates:
            new_lines.append(_format_env_line(k_clean, updates[k_clean]))
            seen.add(k_clean)
        else:
            new_lines.append(line)

    for k, v in updates.items():
        if k not in seen:
            new_lines.append(_format_env_line(k, v))

    env_file.parent.mkdir(parents=True, exist_ok=True)
    env_file.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")

    # Sync os.environ so Settings.from_env() and browser_use SDK read the new configuration
    for k, v in updates.items():
        if v:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)

    reloaded = Settings.from_env()
    if base_settings is not None:
        return replace(
            reloaded,
            database_path=base_settings.database_path,
            auth_mode=base_settings.auth_mode,
            default_local_role=base_settings.default_local_role,
            app_owner_token=base_settings.app_owner_token,
            app_operator_token=base_settings.app_operator_token,
            app_viewer_token=base_settings.app_viewer_token,
        )
    return reloaded


def run_readiness_check(settings: Settings) -> dict[str, Any]:
    """Check local browser availability and model configuration without leaking secrets."""
    secrets = settings.known_secret_values()
    browser_ok = False
    browser_detail = ""
    try:
        from browser_use.browser.local import find_binary

        binary = find_binary(settings.browser_executable_path or None)
        browser_ok = True
        browser_detail = f"Found local browser: {Path(binary).name} ({binary})"
    except Exception as exc:
        browser_detail = redact_text(str(exc), secrets)

    provider, model = settings.resolved_provider()
    model_ok = settings.has_model_credentials()
    if model_ok and provider and model:
        model_detail = f"Configured provider '{provider}' with model '{model}'."
        try:
            from browser_use.llm import resolve_model

            from app.browser_adapter import _build_chat_model

            chat = _build_chat_model(settings)
            resolve_model(chat)
        except Exception as exc:
            model_ok = False
            model_detail = f"Model resolution error: {redact_text(str(exc), secrets)}"
    else:
        model_detail = (
            "No LLM API key configured yet. Planning works in heuristic mode; browser execution requires an API key."
        )

    return {
        "browser_ready": browser_ok,
        "browser_detail": browser_detail,
        "model_ready": model_ok,
        "model_detail": model_detail,
        "provider": provider,
        "model": model,
    }
