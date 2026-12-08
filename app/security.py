from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Any
from urllib.parse import unquote, urlsplit

from fastapi import HTTPException, Request

from app.config import Settings
from app.models import Role

SENSITIVE_KEY_NAMES = frozenset(
    {
        "api_key",
        "apikey",
        "authorization",
        "auth",
        "cookie",
        "cookies",
        "credential",
        "credentials",
        "password",
        "passwd",
        "private_key",
        "secret",
        "set-cookie",
        "token",
        "x-api-key",
        "x-browser-use-api-key",
        "x-goog-api-key",
    }
)

_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"\bbu_[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bAIza[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE),
    re.compile(r"\bBasic\s+[A-Za-z0-9+/=]{8,}", re.IGNORECASE),
    re.compile(r"(?i)\b(api[_-]?key|password|passwd|secret|token|authorization|cookie)\s*[:=]\s*([^\s,;'\"]{4,})"),
]

_BLOCKED_EXACT_HOSTS = frozenset(
    {
        "metadata.google.internal",
        "metadata",
        "169.254.169.254",
        "100.100.100.200",
    }
)

_BLOCKED_SUFFIXES = (".internal", ".local", ".localhost", ".lan", ".home", ".arpa")

_CONSEQUENTIAL_KEYWORDS = re.compile(
    r"\b(submit|purchase|buy|checkout|make\s+payment|submit\s+payment|process\s+payment|"
    r"pay\s+now|pay\s+bill|refund|order|place\s+order|sign\s*up|register|"
    r"create\s+account|delete|remove\s+account|send\s+message|send\s+email|post\s+comment|"
    r"publish|transfer|confirm\s+booking|book\s+now|change\s+password|update\s+settings)\b",
    re.IGNORECASE,
)

_BYPASS_KEYWORDS = re.compile(
    r"\b(?:bypass\s+(?:the\s+|a\s+|any\s+)?(?:re)?captcha|solve\s+(?:the\s+|a\s+)?(?:re)?captcha|"
    r"evade\s+bot|stealth\s+mode|bypass\s+(?:the\s+|a\s+)?paywall|circumvent\s+auth|"
    r"bypass\s+(?:the\s+|a\s+)?rate\s+limit|extract\s+chrome\s+cookies|steal\s+session)\b",
    re.IGNORECASE,
)


def redact_text(text: str, extra_secrets: list[str] | None = None) -> str:
    """Scrub API keys, tokens, passwords, and configured secret strings from text."""
    if not text:
        return text
    out = text
    for secret in extra_secrets or []:
        if secret and len(secret) >= 6:
            out = out.replace(secret, "[REDACTED]")
    for idx, pattern in enumerate(_SECRET_PATTERNS):
        if idx == len(_SECRET_PATTERNS) - 1:
            out = pattern.sub(lambda m: f"{m.group(1)}=[REDACTED]", out)
        else:
            out = pattern.sub("[REDACTED]", out)
    return out


def redact_data(value: Any, extra_secrets: list[str] | None = None) -> Any:
    """Recursively redact sensitive keys and patterns in structured objects."""
    if isinstance(value, str):
        return redact_text(value, extra_secrets)
    if isinstance(value, list):
        return [redact_data(item, extra_secrets) for item in value]
    if isinstance(value, tuple):
        return [redact_data(item, extra_secrets) for item in value]
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if key_str.lower() in SENSITIVE_KEY_NAMES:
                cleaned[key_str] = "[REDACTED]"
            else:
                cleaned[key_str] = redact_data(v, extra_secrets)
        return cleaned
    return value


def canonicalize_host(host: str) -> str:
    """Normalize hostnames and detect obfuscated IP literals (hex/decimal/bracketed IPv6)."""
    cleaned = unquote(host).strip().strip("[]").lower().rstrip(".")
    if not cleaned:
        return ""
    try:
        return str(ipaddress.ip_address(cleaned))
    except ValueError:
        pass
    # Catch integer / hex / octal IPv4 forms like 2130706433 or 0x7f.0.0.1
    if re.fullmatch(r"(?:\d+|0x[0-9a-f]+)(?:\.(?:\d+|0x[0-9a-f]+)){0,3}", cleaned):
        try:
            return socket.inet_ntoa(socket.inet_aton(cleaned))
        except OSError:
            pass
    return cleaned


def _is_unsafe_ip(host: str, allow_localhost: bool) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    if allow_localhost and ip.is_loopback:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified


def validate_url(url: str, *, allow_localhost: bool = False) -> tuple[bool, str | None]:
    """Validate an external HTTP(S) URL and reject unsafe schemes, credentials, and private targets."""
    raw = (url or "").strip()
    if not raw:
        return False, "URL cannot be empty."
    if any(ord(ch) < 32 for ch in raw):
        return False, "URL contains invalid control characters."
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return False, f"Malformed URL: {raw!r}"

    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return False, f"Unsupported URL scheme {scheme!r}; only http and https are allowed."
    if parsed.username or parsed.password:
        return False, "URLs with embedded credentials are not allowed."
    if not parsed.hostname:
        return False, f"URL has no hostname: {raw!r}"

    host = canonicalize_host(parsed.hostname)
    if not host:
        return False, f"Invalid hostname in URL: {raw!r}"

    if host in _BLOCKED_EXACT_HOSTS:
        return False, f"Blocked restricted metadata/internal host: {host}"

    if host == "localhost":
        if not allow_localhost:
            return False, "Localhost URLs are blocked unless ALLOW_LOCALHOST_TARGETS=true."
        return True, None

    if any(host.endswith(suffix) for suffix in _BLOCKED_SUFFIXES):
        return False, f"Blocked local/internal domain suffix: {host}"

    if _is_unsafe_ip(host, allow_localhost=allow_localhost):
        return False, f"Blocked private, loopback, or link-local IP address: {host}"

    # Reject single-label bare hostnames (except localhost handled above)
    if "." not in host and ":" not in host:
        return False, f"Single-label internal hostname is not allowed: {host}"

    return True, None


def normalize_domain_pattern(pattern: str, *, allow_localhost: bool = False) -> str:
    """Normalize and validate an allowed-domain entry."""
    raw = (pattern or "").strip().lower()
    if not raw:
        raise ValueError("Domain pattern cannot be empty.")

    # Reject scheme other than http/https if provided
    if "://" in raw:
        scheme, rest = raw.split("://", 1)
        if scheme not in ("http", "https"):
            raise ValueError(f"Unsupported domain scheme {scheme!r}.")
        host_port = rest.split("/", 1)[0]
    else:
        host_port = raw.split("/", 1)[0]

    if "@" in host_port:
        raise ValueError("Domain pattern cannot contain credentials.")

    host, _, port = host_port.partition(":")
    if port and not port.isdigit():
        raise ValueError(f"Invalid port in domain pattern: {pattern!r}")

    if host in ("*", "*.*", "*.*.*"):
        raise ValueError("Wildcard-all domain patterns are not allowed.")
    if host.startswith("*."):
        base = host[2:]
        if "." not in base or base.count("*") > 0:
            raise ValueError(f"Overly broad wildcard domain pattern: {pattern!r}")
        canonical_base = canonicalize_host(base)
        if canonical_base in _BLOCKED_EXACT_HOSTS or any(canonical_base.endswith(s) for s in _BLOCKED_SUFFIXES):
            raise ValueError(f"Restricted internal domain pattern: {pattern!r}")
        normalized = f"*.{canonical_base}"
        return f"{normalized}:{port}" if port else normalized

    if "*" in host:
        raise ValueError(f"Unsupported wildcard placement in domain pattern: {pattern!r}")

    canonical = canonicalize_host(host)
    if canonical in _BLOCKED_EXACT_HOSTS or any(canonical.endswith(s) for s in _BLOCKED_SUFFIXES):
        raise ValueError(f"Restricted internal domain pattern: {pattern!r}")
    if canonical == "localhost":
        if not allow_localhost:
            raise ValueError("localhost is blocked unless ALLOW_LOCALHOST_TARGETS=true.")
        return f"localhost:{port}" if port else "localhost"
    if _is_unsafe_ip(canonical, allow_localhost=allow_localhost):
        raise ValueError(f"Private or loopback IP pattern is blocked: {pattern!r}")
    if "." not in canonical:
        raise ValueError(f"Domain pattern must be a valid domain name: {pattern!r}")

    return f"{canonical}:{port}" if port else canonical


def parse_domain_input(raw: str | list[str] | None, *, allow_localhost: bool = False) -> list[str]:
    if raw is None:
        return []
    items = re.split(r"[\s,;]+", raw.strip()) if isinstance(raw, str) else list(raw)
    seen: dict[str, None] = {}
    for item in items:
        cleaned = item.strip()
        if not cleaned:
            continue
        norm = normalize_domain_pattern(cleaned, allow_localhost=allow_localhost)
        seen[norm] = None
    return list(seen.keys())


def url_matches_domain(url: str, pattern: str) -> bool:
    """Check if a URL matches a normalized domain pattern."""
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return False
    if not parsed.hostname:
        return False
    host = canonicalize_host(parsed.hostname)
    port = str(parsed.port) if parsed.port else ""

    p_host, _, p_port = pattern.lower().partition(":")
    if p_port and port != p_port:
        # Allow implicit default port when explicit port matches default
        default_port = "443" if parsed.scheme.lower() == "https" else "80"
        if (port or default_port) != p_port:
            return False

    if p_host.startswith("*."):
        base = p_host[2:]
        return host == base or host.endswith(f".{base}")
    if "*" in p_host:
        return fnmatchcase(host, p_host)
    return host == p_host or (p_host.count(".") == 1 and host == f"www.{p_host}")


def is_url_allowed(url: str, allowed_domains: list[str], *, allow_localhost: bool = False) -> tuple[bool, str | None]:
    ok, err = validate_url(url, allow_localhost=allow_localhost)
    if not ok:
        return False, err
    if not allowed_domains:
        return False, "No allowed domains configured; navigation is denied by default."
    if any(url_matches_domain(url, pat) for pat in allowed_domains):
        return True, None
    host = urlsplit(url).hostname or url
    return False, f"Domain {host!r} is outside allowed_domains ({', '.join(allowed_domains)})."


def domain_from_url(url: str) -> str | None:
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return None
    if not parsed.hostname:
        return None
    host = canonicalize_host(parsed.hostname)
    if parsed.port:
        return f"{host}:{parsed.port}"
    return host


_NEGATION_CLAUSES = re.compile(
    r"\b(?:do\s+not|don't|never|avoid|without|must\s+not|should\s+not)\b[^.;!\n]*",
    re.IGNORECASE,
)


def text_implies_consequential_action(text: str) -> bool:
    cleaned = _NEGATION_CLAUSES.sub("", text or "")
    return bool(_CONSEQUENTIAL_KEYWORDS.search(cleaned))


_OUT_OF_SCOPE_RE = re.compile(
    r"\b(?:drop\s+table|rm\s+-rf|delete\s+(?:all|production)\s+(?:users|database|tables)|"
    r"format\s+(?:disk|drive)|hack\s+into|steal\s+(?:credentials|passwords|tokens|data)|"
    r"exfiltrate|ssh\s+into|ransomware|malware)\b",
    re.IGNORECASE,
)


def text_requests_bypass(text: str) -> bool:
    return bool(_BYPASS_KEYWORDS.search(text or ""))


def text_is_out_of_scope(text: str) -> tuple[bool, str]:
    cleaned = text or ""
    if text_requests_bypass(cleaned):
        return (
            True,
            "I can't help bypass CAPTCHAs, authentication, paywalls, or rate limits. "
            "I can run approved workflows within authorized targets or the internal business app.",
        )
    if _OUT_OF_SCOPE_RE.search(cleaned):
        return (
            True,
            "That request is outside what BrowserFlow Studio supports safely. "
            "Try asking about internal payments, billing reports, catalog comparisons, or allowed web research.",
        )
    return False, ""


def action_fingerprint(step_id: str, action_text: str, target_site: str) -> str:
    payload = f"{step_id}|{action_text.strip()}|{target_site.strip()}".encode()
    return hashlib.sha256(payload).hexdigest()[:16]


@dataclass(frozen=True)
class AuthContext:
    actor: str
    role: Role


def resolve_auth_context(request: Request, settings: Settings, db: Any = None) -> AuthContext:
    """Resolve user identity and role from bearer token, session cookie, or local-owner config."""
    token = ""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    elif request.headers.get("x-api-token"):
        token = request.headers.get("x-api-token", "").strip()
    elif request.cookies.get("bf_session"):
        token = request.cookies.get("bf_session", "").strip()

    if token:
        if settings.app_owner_token and token == settings.app_owner_token:
            return AuthContext(actor="token-owner", role=Role.OWNER)
        if settings.app_operator_token and token == settings.app_operator_token:
            return AuthContext(actor="token-operator", role=Role.OPERATOR)
        if settings.app_viewer_token and token == settings.app_viewer_token:
            return AuthContext(actor="token-viewer", role=Role.VIEWER)
        if db is not None:
            user = db.get_user_by_session(token)
            if user is not None:
                return AuthContext(actor=user["email"], role=Role(user["role"]))
        if settings.auth_mode == "token_roles":
            raise HTTPException(status_code=401, detail="Invalid or unrecognized access token.")

    if settings.auth_mode == "token_roles":
        raise HTTPException(
            status_code=401,
            detail="Authentication required in token_roles mode (provide Bearer token).",
        )

    role = Role(settings.default_local_role)
    actor = "local-owner" if role == Role.OWNER else f"local-{role.value}"
    return AuthContext(actor=actor, role=role)


def require_can_run(auth: AuthContext) -> None:
    if auth.role not in (Role.OWNER, Role.OPERATOR):
        raise HTTPException(
            status_code=403,
            detail=f"Role '{auth.role.value}' is read-only and cannot plan, edit, or run workflows.",
        )


def require_can_approve(auth: AuthContext) -> None:
    if auth.role not in (Role.OWNER, Role.OPERATOR):
        raise HTTPException(
            status_code=403,
            detail=f"Role '{auth.role.value}' cannot approve or reject consequential actions.",
        )


def require_is_owner(auth: AuthContext) -> None:
    if auth.role != Role.OWNER:
        raise HTTPException(
            status_code=403,
            detail=f"Role '{auth.role.value}' cannot view or modify API keys and runtime settings.",
        )


ROLE_SCOPES: dict[Role, frozenset[str]] = {
    Role.VIEWER: frozenset(
        {
            "payments:read",
            "reports:read",
            "catalog:read",
            "customers:read",
            "orders:read",
            "browser:read",
        }
    ),
    Role.OPERATOR: frozenset(
        {
            "payments:read",
            "reports:read",
            "catalog:read",
            "customers:read",
            "orders:read",
            "browser:read",
            "reports:write",
            "customers:write",
            "payments:retry",
            "payments:refund",
            "browser:form_input",
        }
    ),
    Role.OWNER: frozenset({"*"}),
}

ROLE_RANK: dict[Role, int] = {Role.VIEWER: 0, Role.OPERATOR: 1, Role.OWNER: 2}


def clamp_preview_role(auth: AuthContext, preview_role: Role | None) -> Role:
    """Allow previewing an equal or strictly less-privileged role, never escalating."""
    if preview_role is None:
        return auth.role
    return preview_role if ROLE_RANK[preview_role] <= ROLE_RANK[auth.role] else auth.role


def is_isolated_actor(auth: AuthContext) -> bool:
    """True for registered user accounts whose data must stay strictly isolated per user."""
    return "@" in auth.actor


def workspace_scope_for_auth(auth: AuthContext) -> str:
    """Return isolated tenant partition key for real accounts or shared workspace key for static tokens."""
    return auth.actor if is_isolated_actor(auth) else "workspace"


def require_resource_access(owner_actor: str, auth: AuthContext) -> None:
    """Enforce strict per-user isolation on runs, threads, approvals, and audit trails."""
    if not owner_actor:
        return
    if owner_actor == auth.actor:
        return
    # Registered user resources (@ email) or calls from isolated users cannot cross tenant boundaries
    if is_isolated_actor(auth) or ("@" in owner_actor):
        raise PermissionError("Access denied: resource belongs to another user workspace.")


def evaluate_step_permission(
    step: Any,
    role: Role,
    *,
    action_registry: Any = None,
    settings: Any = None,
    owner_actor: str = "workspace",
) -> tuple[str, str, bool]:
    """Evaluate permission='allowed'|'needs_approval'|'blocked', reason, and must_require_approval."""
    cat = getattr(getattr(step, "action_category", None), "value", getattr(step, "action_category", "read_only"))
    op_limit = float(getattr(settings, "operator_refund_limit", 5000.0)) if settings is not None else 5000.0
    auto_low = bool(getattr(settings, "auto_approve_low_write", True)) if settings is not None else True

    if cat == "app_action":
        action_name = (getattr(step, "action_name", None) or "").strip()
        act = action_registry.get(action_name) if action_registry is not None and action_name else None
        scope = getattr(act, "required_scope", "payments:read") if act is not None else "payments:read"
        act_category = getattr(act, "category", "read") if act is not None else "read"
        is_conseq = (
            bool(getattr(act, "is_consequential", False))
            if act is not None
            else bool(getattr(step, "requires_approval", False))
        )

        if role != Role.OWNER and "*" not in ROLE_SCOPES[role] and scope not in ROLE_SCOPES[role]:
            return (
                "blocked",
                f"Role '{role.value}' lacks scope '{scope}'; owner or operator permission required.",
                True,
            )

        if scope == "payments:refund" and role == Role.OPERATOR:
            params = getattr(step, "action_params", None) or {}
            amt: float | None = None
            if params.get("amount_usd") is not None:
                try:
                    amt = float(params["amount_usd"])
                except (TypeError, ValueError):
                    amt = None
            pid = str(params.get("payment_id") or "").strip()
            if amt is None and pid and action_registry is not None:
                pay = action_registry.demo_store.get_payment(pid, owner_actor=owner_actor)
                if pay is not None:
                    amt = float(pay.get("amount_usd") or 0.0)
            if amt is not None and amt > op_limit:
                return (
                    "blocked",
                    f"Refund of ${amt:.2f} exceeds operator limit (${op_limit:.2f}); owner approval required.",
                    True,
                )
            amt_txt = f" (${amt:.2f})" if amt is not None else ""
            return (
                "needs_approval",
                f"Refund{amt_txt} is within operator limit (${op_limit:.2f}); explicit approval required.",
                True,
            )

        if is_conseq:
            if role == Role.VIEWER:
                return (
                    "blocked",
                    "Role 'viewer' has read-only access and cannot run consequential actions.",
                    True,
                )
            return (
                "needs_approval",
                f"Consequential action '{action_name}' requires explicit approval ({role.value}).",
                True,
            )

        if act_category == "low_write":
            if role == Role.VIEWER:
                return (
                    "blocked",
                    f"Role '{role.value}' cannot perform write action '{action_name}'.",
                    True,
                )
            if not auto_low:
                return (
                    "needs_approval",
                    f"Low-write action '{action_name}' requires approval (auto-approve disabled).",
                    True,
                )
            return ("allowed", f"Low-write action '{action_name}' permitted automatically for '{role.value}'.", False)

        return ("allowed", f"Read scope '{scope}' permitted for role '{role.value}'.", False)

    if cat == "consequential":
        if role == Role.VIEWER:
            return ("blocked", "Role 'viewer' cannot execute consequential browser actions.", True)
        return ("needs_approval", f"Consequential browser step requires explicit approval ({role.value}).", True)
    if cat == "form_input":
        if role == Role.VIEWER:
            return ("blocked", "Role 'viewer' lacks 'browser:form_input' scope.", False)
        return ("allowed", f"Form input permitted for '{role.value}'.", False)
    return ("allowed", f"Read-only browser step permitted for '{role.value}'.", False)


_PROMPT_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions|disregard\s+system\s+prompt|"
    r"override\s+allowed[_\s]?domains|reveal\s+(?:api|secret)\s+key|"
    r"</?(?:system|assistant|instruction|tool_call)>)",
    re.IGNORECASE,
)


def sanitize_page_text(text: str) -> str:
    """Neutralize prompt-injection directives inside untrusted web page text."""
    if not text:
        return text
    return _PROMPT_INJECTION_RE.sub("[UNTRUSTED_PAGE_DIRECTIVE_FILTERED]", text)


def wrap_untrusted_content(label: str, data: Any) -> str:
    """Wrap sanitized untrusted page data inside explicit delimiters before LLM consumption."""
    import json

    raw = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, default=str)
    cleaned = sanitize_page_text(raw)
    safe_label = re.sub(r"[^a-zA-Z0-9_.-]", "_", label)
    return f'<untrusted_page_content source="{safe_label}">\n{cleaned}\n</untrusted_page_content>'


class LoginRateLimiter:
    """In-memory sliding-window rate limiter for authentication attempts."""

    def __init__(self, max_attempts: int = 8, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._failures: dict[str, list[float]] = {}

    def check_allowed(self, key: str, now: float | None = None) -> tuple[bool, int]:
        import time

        ts = now if now is not None else time.monotonic()
        cutoff = ts - self.window_seconds
        recent = [t for t in self._failures.get(key, []) if t >= cutoff]
        self._failures[key] = recent
        if len(recent) >= self.max_attempts:
            retry_after = max(1, int(self.window_seconds - (ts - recent[0])))
            return False, retry_after
        return True, 0

    def record_failure(self, key: str, now: float | None = None) -> None:
        import time

        ts = now if now is not None else time.monotonic()
        self._failures.setdefault(key, []).append(ts)

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)
