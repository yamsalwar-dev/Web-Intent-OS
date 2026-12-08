from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.models import (
    ApprovalRequest,
    AuditEvent,
    ChatMessage,
    ChatThread,
    OutputFormat,
    RunRecord,
    RunStatus,
    StepExecutionResult,
    WorkflowPlan,
    utc_now_iso,
)
from app.security import redact_data, redact_text


class Database:
    """SQLite persistence for workflow runs, step results, approvals, and append-only audit events."""

    def __init__(self, db_path: str | Path, secrets: list[str] | None = None) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._secrets = list(secrets or [])
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    status TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    starting_url TEXT,
                    requested_allowed_domains_json TEXT NOT NULL,
                    output_format TEXT NOT NULL,
                    plan_json TEXT,
                    final_output TEXT,
                    final_structured_json TEXT,
                    verification_summary_json TEXT,
                    browser_session_id TEXT,
                    error TEXT
                );

                CREATE TABLE IF NOT EXISTS run_steps (
                    run_id TEXT NOT NULL,
                    step_order INTEGER NOT NULL,
                    step_id TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    PRIMARY KEY (run_id, step_id),
                    FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    approval_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    step_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    approval_json TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    role TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    step_id TEXT,
                    message TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_audit_run_id ON audit_events(run_id, id);

                CREATE TABLE IF NOT EXISTS chat_threads (
                    thread_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    active_run_id TEXT
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    message_id TEXT PRIMARY KEY,
                    thread_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    run_id TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (thread_id) REFERENCES chat_threads(thread_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_chat_msg_thread ON chat_messages(thread_id, created_at);

                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'owner',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_sessions (
                    token TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                );
                """
            )
            self._ensure_columns_locked("runs", {"archived": "INTEGER NOT NULL DEFAULT 0"})
            self._ensure_columns_locked(
                "audit_events",
                {
                    "prev_hash": "TEXT NOT NULL DEFAULT ''",
                    "event_hash": "TEXT NOT NULL DEFAULT ''",
                    "acting_role": "TEXT NOT NULL DEFAULT ''",
                    "plan_version": "INTEGER NOT NULL DEFAULT 1",
                    "state_diff_json": "TEXT NOT NULL DEFAULT '[]'",
                    "latency_ms": "INTEGER",
                },
            )
            self._conn.commit()

    def _ensure_columns_locked(self, table: str, columns: dict[str, str]) -> None:
        existing = {row[1] for row in self._conn.execute(f"PRAGMA table_info({table})").fetchall()}
        for col_name, col_def in columns.items():
            if col_name not in existing:
                self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def update_secrets(self, secrets: list[str]) -> None:
        with self._lock:
            self._secrets = list(secrets)

    def create_run(self, run: RunRecord) -> RunRecord:
        safe_prompt = redact_text(run.prompt, self._secrets)
        safe_plan_json = json.dumps(redact_data(run.plan.model_dump(mode="json"), self._secrets)) if run.plan else None
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO runs (
                    run_id, created_at, updated_at, created_by, status, prompt,
                    starting_url, requested_allowed_domains_json, output_format,
                    plan_json, final_output, final_structured_json,
                    verification_summary_json, browser_session_id, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    run.created_at,
                    run.updated_at,
                    run.created_by,
                    run.status.value,
                    safe_prompt,
                    run.starting_url,
                    json.dumps(run.requested_allowed_domains),
                    run.output_format.value,
                    safe_plan_json,
                    redact_text(run.final_output, self._secrets) if run.final_output else None,
                    json.dumps(redact_data(run.final_structured, self._secrets))
                    if run.final_structured is not None
                    else None,
                    json.dumps(redact_data(run.verification_summary, self._secrets))
                    if run.verification_summary is not None
                    else None,
                    run.browser_session_id,
                    redact_text(run.error, self._secrets) if run.error else None,
                ),
            )
            for idx, sr in enumerate(run.step_results):
                self._upsert_step_locked(run.run_id, idx, sr)
            self._conn.commit()
        return self.get_run(run.run_id) or run

    def update_run_fields(
        self,
        run_id: str,
        *,
        status: RunStatus | None = None,
        plan: WorkflowPlan | None = None,
        final_output: str | None = None,
        final_structured: dict[str, Any] | None = None,
        verification_summary: dict[str, Any] | None = None,
        browser_session_id: str | None = None,
        error: str | None = None,
        clear_error: bool = False,
    ) -> None:
        updates: list[str] = ["updated_at = ?"]
        params: list[Any] = [utc_now_iso()]
        if status is not None:
            updates.append("status = ?")
            params.append(status.value)
        if plan is not None:
            updates.append("plan_json = ?")
            params.append(json.dumps(redact_data(plan.model_dump(mode="json"), self._secrets)))
        if final_output is not None:
            updates.append("final_output = ?")
            params.append(redact_text(final_output, self._secrets))
        if final_structured is not None:
            updates.append("final_structured_json = ?")
            params.append(json.dumps(redact_data(final_structured, self._secrets)))
        if verification_summary is not None:
            updates.append("verification_summary_json = ?")
            params.append(json.dumps(redact_data(verification_summary, self._secrets)))
        if browser_session_id is not None:
            updates.append("browser_session_id = ?")
            params.append(browser_session_id)
        if clear_error:
            updates.append("error = NULL")
        elif error is not None:
            updates.append("error = ?")
            params.append(redact_text(error, self._secrets))

        params.append(run_id)
        with self._lock:
            self._conn.execute(
                f"UPDATE runs SET {', '.join(updates)} WHERE run_id = ?",
                params,
            )
            self._conn.commit()

    def replace_steps(self, run_id: str, step_results: list[StepExecutionResult]) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM run_steps WHERE run_id = ?", (run_id,))
            for idx, sr in enumerate(step_results):
                self._upsert_step_locked(run_id, idx, sr)
            self._conn.execute("UPDATE runs SET updated_at = ? WHERE run_id = ?", (utc_now_iso(), run_id))
            self._conn.commit()

    def save_step_result(self, run_id: str, order: int, step_result: StepExecutionResult) -> None:
        with self._lock:
            self._upsert_step_locked(run_id, order, step_result)
            self._conn.execute("UPDATE runs SET updated_at = ? WHERE run_id = ?", (utc_now_iso(), run_id))
            self._conn.commit()

    def _upsert_step_locked(self, run_id: str, order: int, step_result: StepExecutionResult) -> None:
        payload = json.dumps(redact_data(step_result.model_dump(mode="json"), self._secrets))
        self._conn.execute(
            """
            INSERT INTO run_steps (run_id, step_order, step_id, result_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(run_id, step_id) DO UPDATE SET
                step_order = excluded.step_order,
                result_json = excluded.result_json
            """,
            (run_id, order, step_result.step_id, payload),
        )

    def save_approval(self, approval: ApprovalRequest) -> None:
        payload = json.dumps(redact_data(approval.model_dump(mode="json"), self._secrets))
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO approvals (approval_id, run_id, step_id, created_at, approval_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(approval_id) DO UPDATE SET
                    approval_json = excluded.approval_json
                """,
                (
                    approval.approval_id,
                    approval.run_id,
                    approval.step_id,
                    utc_now_iso(),
                    payload,
                ),
            )
            self._conn.commit()

    @staticmethod
    def _compute_audit_hash(
        *,
        prev_hash: str,
        run_id: str,
        timestamp: str,
        actor: str,
        role: str,
        acting_role: str,
        event_type: str,
        step_id: str | None,
        message: str,
        details_json: str,
        plan_version: int,
        state_diff_json: str,
        latency_ms: int | None,
    ) -> str:
        payload = json.dumps(
            {
                "prev_hash": prev_hash,
                "run_id": run_id,
                "timestamp": timestamp,
                "actor": actor,
                "role": role,
                "acting_role": acting_role,
                "event_type": event_type,
                "step_id": step_id,
                "message": message,
                "details_json": details_json,
                "plan_version": plan_version,
                "state_diff_json": state_diff_json,
                "latency_ms": latency_ms,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def append_audit_event(
        self,
        *,
        run_id: str,
        actor: str,
        role: str,
        event_type: str,
        message: str,
        step_id: str | None = None,
        details: dict[str, Any] | None = None,
        plan_version: int = 1,
        state_diff: list[dict[str, Any]] | None = None,
        latency_ms: int | None = None,
    ) -> AuditEvent:
        """Append-only tamper-evident hash-chained audit event writer with automatic secret redaction."""
        ts = utc_now_iso()
        safe_msg = redact_text(message, self._secrets)
        safe_details = redact_data(details or {}, self._secrets)
        diff_list = state_diff if state_diff is not None else list(safe_details.get("state_diff") or [])
        safe_diff = redact_data(diff_list, self._secrets)
        details_json = json.dumps(safe_details, sort_keys=True)
        diff_json = json.dumps(safe_diff, sort_keys=True)
        acting_role = role
        with self._lock:
            prev_row = self._conn.execute("SELECT event_hash FROM audit_events ORDER BY id DESC LIMIT 1").fetchone()
            prev_hash = str(prev_row["event_hash"]) if prev_row and prev_row["event_hash"] else "GENESIS"
            event_hash = self._compute_audit_hash(
                prev_hash=prev_hash,
                run_id=run_id,
                timestamp=ts,
                actor=actor,
                role=role,
                acting_role=acting_role,
                event_type=event_type,
                step_id=step_id,
                message=safe_msg,
                details_json=details_json,
                plan_version=plan_version,
                state_diff_json=diff_json,
                latency_ms=latency_ms,
            )
            cur = self._conn.execute(
                """
                INSERT INTO audit_events (
                    run_id, timestamp, actor, role, acting_role, event_type, step_id, message,
                    details_json, prev_hash, event_hash, plan_version, state_diff_json, latency_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    ts,
                    actor,
                    role,
                    acting_role,
                    event_type,
                    step_id,
                    safe_msg,
                    details_json,
                    prev_hash,
                    event_hash,
                    plan_version,
                    diff_json,
                    latency_ms,
                ),
            )
            self._conn.commit()
            event_id = int(cur.lastrowid or 0)
        return AuditEvent(
            id=event_id,
            run_id=run_id,
            timestamp=ts,
            actor=actor,
            role=role,
            acting_role=acting_role,
            event_type=event_type,
            step_id=step_id,
            message=safe_msg,
            details=safe_details,
            plan_version=plan_version,
            state_diff=safe_diff,
            latency_ms=latency_ms,
            prev_hash=prev_hash,
            event_hash=event_hash,
        )

    def verify_audit_chain(self, run_id: str | None = None) -> dict[str, Any]:
        """Verify canonical SHA-256 hash chain across all persisted audit_events."""
        with self._lock:
            rows = self._conn.execute("SELECT * FROM audit_events ORDER BY id ASC").fetchall()

        expected_prev = "GENESIS"
        checked = 0
        run_checked = 0
        for row in rows:
            checked += 1
            if run_id and row["run_id"] == run_id:
                run_checked += 1
            stored_prev = str(row["prev_hash"] or "")
            stored_hash = str(row["event_hash"] or "")
            if not stored_hash:
                return {
                    "valid": False,
                    "total_checked": checked,
                    "run_events_checked": run_checked,
                    "broken_id": int(row["id"]),
                    "reason": f"Audit event #{row['id']} is missing event_hash.",
                }
            if stored_prev != expected_prev:
                return {
                    "valid": False,
                    "total_checked": checked,
                    "run_events_checked": run_checked,
                    "broken_id": int(row["id"]),
                    "reason": f"Chain break at event #{row['id']}: prev_hash mismatch.",
                }
            recomputed = self._compute_audit_hash(
                prev_hash=stored_prev,
                run_id=str(row["run_id"]),
                timestamp=str(row["timestamp"]),
                actor=str(row["actor"]),
                role=str(row["role"]),
                acting_role=str(row["acting_role"] or row["role"]),
                event_type=str(row["event_type"]),
                step_id=row["step_id"],
                message=str(row["message"]),
                details_json=str(row["details_json"]),
                plan_version=int(row["plan_version"] or 1),
                state_diff_json=str(row["state_diff_json"] or "[]"),
                latency_ms=row["latency_ms"],
            )
            if not hmac.compare_digest(recomputed, stored_hash):
                return {
                    "valid": False,
                    "total_checked": checked,
                    "run_events_checked": run_checked,
                    "broken_id": int(row["id"]),
                    "reason": f"Tampered payload detected at audit event #{row['id']}.",
                }
            expected_prev = stored_hash

        return {
            "valid": True,
            "total_checked": checked,
            "run_events_checked": run_checked if run_id else checked,
            "broken_id": None,
            "reason": f"All {checked} tamper-evident audit event(s) verified intact.",
        }

    def get_audit_events(self, run_id: str) -> list[AuditEvent]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM audit_events WHERE run_id = ? ORDER BY id ASC",
                (run_id,),
            ).fetchall()
        return [
            AuditEvent(
                id=row["id"],
                run_id=row["run_id"],
                timestamp=row["timestamp"],
                actor=row["actor"],
                role=row["role"],
                acting_role=str(row["acting_role"] or row["role"]),
                event_type=row["event_type"],
                step_id=row["step_id"],
                message=row["message"],
                details=json.loads(row["details_json"]),
                plan_version=int(row["plan_version"] or 1) if "plan_version" in row.keys() else 1,
                state_diff=json.loads(row["state_diff_json"]) if "state_diff_json" in row.keys() else [],
                latency_ms=row["latency_ms"] if "latency_ms" in row.keys() else None,
                prev_hash=str(row["prev_hash"] or "") if "prev_hash" in row.keys() else "",
                event_hash=str(row["event_hash"] or "") if "event_hash" in row.keys() else "",
            )
            for row in rows
        ]

    def get_run(self, run_id: str) -> RunRecord | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if not row:
                return None
            step_rows = self._conn.execute(
                "SELECT result_json FROM run_steps WHERE run_id = ? ORDER BY step_order ASC",
                (run_id,),
            ).fetchall()
            approval_rows = self._conn.execute(
                "SELECT approval_json FROM approvals WHERE run_id = ? ORDER BY rowid ASC",
                (run_id,),
            ).fetchall()
        return self._row_to_run(row, step_rows, approval_rows)

    def archive_stale_drafts(self, older_than_hours: int = 24) -> int:
        cutoff = (datetime.now(UTC) - timedelta(hours=older_than_hours)).isoformat()
        with self._lock:
            cur = self._conn.execute(
                "UPDATE runs SET archived = 1 WHERE status = 'draft' AND archived = 0 AND updated_at < ?",
                (cutoff,),
            )
            self._conn.commit()
            return int(cur.rowcount or 0)

    def list_runs(
        self,
        limit: int = 50,
        *,
        status: str | None = None,
        include_archived: bool = False,
        actor: str | None = None,
    ) -> list[RunRecord]:
        self.archive_stale_drafts(older_than_hours=24)
        clauses: list[str] = []
        params: list[Any] = []
        if not include_archived:
            clauses.append("archived = 0")
        if status and status != "all":
            clauses.append("status = ?")
            params.append(status)
        if actor:
            clauses.append("created_by = ?")
            params.append(actor)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM runs {where_sql} ORDER BY created_at DESC LIMIT ?",
                params,
            ).fetchall()
            results: list[RunRecord] = []
            for row in rows:
                run_id = row["run_id"]
                step_rows = self._conn.execute(
                    "SELECT result_json FROM run_steps WHERE run_id = ? ORDER BY step_order ASC",
                    (run_id,),
                ).fetchall()
                approval_rows = self._conn.execute(
                    "SELECT approval_json FROM approvals WHERE run_id = ? ORDER BY rowid ASC",
                    (run_id,),
                ).fetchall()
                results.append(self._row_to_run(row, step_rows, approval_rows))
        return results

    @staticmethod
    def _row_to_run(
        row: sqlite3.Row,
        step_rows: list[sqlite3.Row],
        approval_rows: list[sqlite3.Row],
    ) -> RunRecord:
        plan = WorkflowPlan.model_validate_json(row["plan_json"]) if row["plan_json"] else None
        steps = [StepExecutionResult.model_validate_json(sr["result_json"]) for sr in step_rows]
        approvals = [ApprovalRequest.model_validate_json(ar["approval_json"]) for ar in approval_rows]
        pending = next((a for a in reversed(approvals) if a.status == "pending"), None)
        return RunRecord(
            run_id=row["run_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            created_by=row["created_by"],
            status=RunStatus(row["status"]),
            prompt=row["prompt"],
            starting_url=row["starting_url"],
            requested_allowed_domains=json.loads(row["requested_allowed_domains_json"]),
            output_format=OutputFormat(row["output_format"]),
            plan=plan,
            step_results=steps,
            pending_approval=pending,
            approvals=approvals,
            final_output=row["final_output"],
            final_structured=json.loads(row["final_structured_json"]) if row["final_structured_json"] else None,
            verification_summary=json.loads(row["verification_summary_json"])
            if row["verification_summary_json"]
            else None,
            browser_session_id=row["browser_session_id"],
            error=row["error"],
            archived=bool(row["archived"]) if "archived" in row.keys() else False,
        )

    def create_chat_thread(self, thread: ChatThread) -> ChatThread:
        safe_title = redact_text(thread.title, self._secrets)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO chat_threads (thread_id, title, created_at, updated_at, created_by, active_run_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    thread.thread_id,
                    safe_title,
                    thread.created_at,
                    thread.updated_at,
                    thread.created_by,
                    thread.active_run_id,
                ),
            )
            self._conn.commit()
        return self.get_chat_thread(thread.thread_id) or thread

    def update_chat_thread(
        self,
        thread_id: str,
        *,
        title: str | None = None,
        active_run_id: str | None = None,
    ) -> None:
        updates = ["updated_at = ?"]
        params: list[Any] = [utc_now_iso()]
        if title is not None:
            updates.append("title = ?")
            params.append(redact_text(title, self._secrets))
        if active_run_id is not None:
            updates.append("active_run_id = ?")
            params.append(active_run_id)
        params.append(thread_id)
        with self._lock:
            self._conn.execute(
                f"UPDATE chat_threads SET {', '.join(updates)} WHERE thread_id = ?",
                params,
            )
            self._conn.commit()

    def get_chat_thread(self, thread_id: str) -> ChatThread | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM chat_threads WHERE thread_id = ?", (thread_id,)).fetchone()
        if not row:
            return None
        return ChatThread(
            thread_id=row["thread_id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            created_by=row["created_by"],
            active_run_id=row["active_run_id"],
        )

    def list_chat_threads(self, limit: int = 40, *, actor: str | None = None) -> list[ChatThread]:
        clauses: list[str] = []
        params: list[Any] = []
        if actor:
            clauses.append("created_by = ?")
            params.append(actor)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM chat_threads {where_sql} ORDER BY updated_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [
            ChatThread(
                thread_id=row["thread_id"],
                title=row["title"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                created_by=row["created_by"],
                active_run_id=row["active_run_id"],
            )
            for row in rows
        ]

    def append_chat_message(self, msg: ChatMessage) -> ChatMessage:
        safe_content = redact_text(msg.content, self._secrets)
        safe_meta = redact_data(msg.metadata, self._secrets)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO chat_messages (message_id, thread_id, role, content, run_id, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.message_id,
                    msg.thread_id,
                    msg.role,
                    safe_content,
                    msg.run_id,
                    json.dumps(safe_meta),
                    msg.created_at,
                ),
            )
            self._conn.execute(
                "UPDATE chat_threads SET updated_at = ? WHERE thread_id = ?",
                (utc_now_iso(), msg.thread_id),
            )
            self._conn.commit()
        return ChatMessage(
            message_id=msg.message_id,
            thread_id=msg.thread_id,
            role=msg.role,
            content=safe_content,
            run_id=msg.run_id,
            metadata=safe_meta,
            created_at=msg.created_at,
        )

    def get_chat_messages(self, thread_id: str) -> list[ChatMessage]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM chat_messages WHERE thread_id = ? ORDER BY rowid ASC",
                (thread_id,),
            ).fetchall()
        return [
            ChatMessage(
                message_id=row["message_id"],
                thread_id=row["thread_id"],
                role=row["role"],
                content=row["content"],
                run_id=row["run_id"],
                metadata=json.loads(row["metadata_json"]),
                created_at=row["created_at"],
            )
            for row in rows
        ]

    # --- User Authentication & Sessions ---

    @staticmethod
    def _hash_password(password: str, salt: bytes | None = None, *, n: int = 131072, r: int = 8, p: int = 1) -> str:
        salt_bytes = salt or secrets.token_bytes(16)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt_bytes,
            n=n,
            r=r,
            p=p,
            maxmem=512 * 1024 * 1024,
        )
        return f"scrypt${n}${r}${p}${salt_bytes.hex()}${derived.hex()}"

    @classmethod
    def _verify_password_with_rehash(cls, password: str, stored_hash: str) -> tuple[bool, bool]:
        try:
            if stored_hash.startswith("scrypt$"):
                parts = stored_hash.split("$")
                if len(parts) != 6:
                    return False, False
                n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
                salt_bytes = bytes.fromhex(parts[4])
                expected = bytes.fromhex(parts[5])
                actual = hashlib.scrypt(
                    password.encode("utf-8"),
                    salt=salt_bytes,
                    n=n,
                    r=r,
                    p=p,
                    maxmem=512 * 1024 * 1024,
                )
                return hmac.compare_digest(actual, expected), (n, r, p) != (131072, 8, 1)
            # Legacy salt:digest format (n=16384) -> verify & mark for transparent upgrade
            salt_hex, digest_hex = stored_hash.split(":", 1)
            salt_bytes = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(digest_hex)
            actual = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt_bytes,
                n=16384,
                r=8,
                p=1,
                maxmem=32 * 1024 * 1024,
            )
            return hmac.compare_digest(actual, expected), True
        except Exception:
            return False, False

    @classmethod
    def _verify_password(cls, password: str, stored_hash: str) -> bool:
        ok, _ = cls._verify_password_with_rehash(password, stored_hash)
        return ok

    def create_user(self, full_name: str, email: str, password: str, role: str = "owner") -> dict[str, Any]:
        normalized_email = email.strip().lower()
        clean_name = full_name.strip()
        if not clean_name:
            raise ValueError("Full name is required.")
        if "@" not in normalized_email or len(normalized_email) < 5:
            raise ValueError("Enter a valid email address.")
        if len(password) < 6:
            raise ValueError("Password must be at least 6 characters.")
        pw_hash = self._hash_password(password)
        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        created_at = utc_now_iso()
        with self._lock:
            existing = self._conn.execute("SELECT 1 FROM users WHERE email = ?", (normalized_email,)).fetchone()
            if existing:
                raise ValueError("An account with this email already exists.")
            self._conn.execute(
                """
                INSERT INTO users (user_id, full_name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, clean_name, normalized_email, pw_hash, role, created_at),
            )
            self._conn.commit()
        return {
            "user_id": user_id,
            "full_name": clean_name,
            "email": normalized_email,
            "role": role,
            "created_at": created_at,
        }

    def authenticate_user(self, email: str, password: str) -> dict[str, Any] | None:
        normalized_email = email.strip().lower()
        with self._lock:
            row = self._conn.execute("SELECT * FROM users WHERE email = ?", (normalized_email,)).fetchone()
        if not row:
            return None
        valid, needs_rehash = self._verify_password_with_rehash(password, row["password_hash"])
        if not valid:
            return None
        if needs_rehash:
            new_hash = self._hash_password(password)
            with self._lock:
                self._conn.execute(
                    "UPDATE users SET password_hash = ? WHERE user_id = ?",
                    (new_hash, row["user_id"]),
                )
                self._conn.commit()
        return {
            "user_id": row["user_id"],
            "full_name": row["full_name"],
            "email": row["email"],
            "role": row["role"],
            "created_at": row["created_at"],
        }

    def create_session(self, user_id: str) -> str:
        token = f"bfs_{secrets.token_urlsafe(32)}"
        created_at = utc_now_iso()
        with self._lock:
            self._conn.execute(
                "INSERT INTO user_sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (token, user_id, created_at),
            )
            self._conn.commit()
        return token

    def get_user_by_session(self, token: str) -> dict[str, Any] | None:
        if not token:
            return None
        with self._lock:
            row = self._conn.execute(
                """
                SELECT u.user_id, u.full_name, u.email, u.role, u.created_at
                FROM user_sessions s
                JOIN users u ON u.user_id = s.user_id
                WHERE s.token = ?
                """,
                (token,),
            ).fetchone()
        if not row:
            return None
        return {
            "user_id": row["user_id"],
            "full_name": row["full_name"],
            "email": row["email"],
            "role": row["role"],
            "created_at": row["created_at"],
        }

    def delete_session(self, token: str) -> None:
        if not token:
            return
        with self._lock:
            self._conn.execute("DELETE FROM user_sessions WHERE token = ?", (token,))
            self._conn.commit()
