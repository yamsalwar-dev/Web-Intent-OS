from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from app.db import Database
from app.models import utc_now_iso


def resolve_billing_month(month_spec: str | None, *, now: datetime | None = None) -> str:
    """Resolve 'current_month', 'last_month', month names, or 'YYYY-MM' dynamically."""
    ref = now or datetime.now(UTC)
    cur_first = ref.replace(day=1)
    prev_last = cur_first - timedelta(days=1)

    raw = (month_spec or "").strip().lower()
    if not raw or raw in ("last_month", "previous_month", "last month", "previous month"):
        return prev_last.strftime("%Y-%m")
    if raw in ("current_month", "this_month", "current month", "this month"):
        return cur_first.strftime("%Y-%m")
    if raw == "all":
        return "all"
    if re.fullmatch(r"\d{4}-\d{2}", raw):
        return raw

    months = {
        "jan": 1,
        "january": 1,
        "feb": 2,
        "february": 2,
        "mar": 3,
        "march": 3,
        "apr": 4,
        "april": 4,
        "may": 5,
        "jun": 6,
        "june": 6,
        "jul": 7,
        "july": 7,
        "aug": 8,
        "august": 8,
        "sep": 9,
        "september": 9,
        "oct": 10,
        "october": 10,
        "nov": 11,
        "november": 11,
        "dec": 12,
        "december": 12,
    }
    if raw in months:
        m_num = months[raw]
        year = ref.year if m_num <= ref.month else ref.year - 1
        return f"{year:04d}-{m_num:02d}"
    return prev_last.strftime("%Y-%m")


def _build_seed_customers(now: datetime | None = None) -> list[dict[str, Any]]:
    ref = (now or datetime.now(UTC)).isoformat()
    return [
        {
            "customer_id": "CUS-01",
            "name": "Acme Corp",
            "email": "billing@acme.example.com",
            "tier": "enterprise",
            "risk_flag": 0,
            "notes": "Reliable enterprise account.",
            "created_at": ref,
        },
        {
            "customer_id": "CUS-02",
            "name": "Northstar Labs",
            "email": "ops@northstar.example.com",
            "tier": "growth",
            "risk_flag": 0,
            "notes": "Requires card backup check.",
            "created_at": ref,
        },
        {
            "customer_id": "CUS-03",
            "name": "Cobalt Studio",
            "email": "pay@cobalt.example.com",
            "tier": "pro",
            "risk_flag": 0,
            "notes": "Temporary gateway timeout observed on retryable invoice.",
            "created_at": ref,
        },
        {
            "customer_id": "CUS-04",
            "name": "Horizon Ops",
            "email": "finance@horizon.example.com",
            "tier": "enterprise",
            "risk_flag": 0,
            "notes": "High-value enterprise contract.",
            "created_at": ref,
        },
        {
            "customer_id": "CUS-05",
            "name": "Summit Retail",
            "email": "ap@summitretail.example.com",
            "tier": "growth",
            "risk_flag": 1,
            "notes": "Multiple declined charges requiring disambiguation before refund.",
            "created_at": ref,
        },
    ]


def _build_seed_products() -> list[dict[str, Any]]:
    return [
        {
            "product_id": "PRD-01",
            "name": "Sony WH-1000XM5",
            "category": "Headphones",
            "price_usd": 399.0,
            "rating": 4.8,
            "stock_qty": 24,
            "features": ["Industry-leading ANC", "30-hour battery", "LDAC Hi-Res Audio", "Multipoint Bluetooth"],
        },
        {
            "product_id": "PRD-02",
            "name": "Bose QC Ultra",
            "category": "Headphones",
            "price_usd": 429.0,
            "rating": 4.7,
            "stock_qty": 18,
            "features": ["Immersive Spatial Audio", "CustomTune calibration", "24-hour battery", "Plush earcups"],
        },
        {
            "product_id": "PRD-03",
            "name": "Apple AirPods Max",
            "category": "Headphones",
            "price_usd": 549.0,
            "rating": 4.6,
            "stock_qty": 11,
            "features": ["Anodized aluminum cups", "Apple H1 dual chips", "Spatial Audio", "USB-C lossless"],
        },
        {
            "product_id": "PRD-04",
            "name": "Keychron Q1 Pro",
            "category": "Keyboards",
            "price_usd": 199.0,
            "rating": 4.8,
            "stock_qty": 32,
            "features": ["CNC aluminum frame", "QMK/VIA wireless", "Hot-swappable switches"],
        },
        {
            "product_id": "PRD-05",
            "name": "Logitech MX Master 3S",
            "category": "Mice",
            "price_usd": 99.0,
            "rating": 4.9,
            "stock_qty": 45,
            "features": ["8000 DPI sensor", "MagSpeed wheel", "Quiet clicks", "USB-C fast charge"],
        },
        {
            "product_id": "PRD-06",
            "name": "Dell UltraSharp U2723QE",
            "category": "Monitors",
            "price_usd": 579.0,
            "rating": 4.7,
            "stock_qty": 14,
            "features": ["27-inch 4K IPS Black", "90W USB-C hub", "98% DCI-P3"],
        },
        {
            "product_id": "PRD-07",
            "name": "CalDigit TS4 Dock",
            "category": "Docks",
            "price_usd": 379.0,
            "rating": 4.8,
            "stock_qty": 19,
            "features": ["18 ports", "Thunderbolt 4 98W PD", "2.5GbE Ethernet"],
        },
        {
            "product_id": "PRD-08",
            "name": "Shure MV7+ Mic",
            "category": "Audio",
            "price_usd": 279.0,
            "rating": 4.7,
            "stock_qty": 22,
            "features": ["USB-C + XLR", "Realtime Denoiser", "Touch LED meter"],
        },
    ]


def _build_seed_payments(now: datetime | None = None) -> list[dict[str, Any]]:
    ref = now or datetime.now(UTC)
    cur_month = ref.strftime("%Y-%m")
    prev_month = resolve_billing_month("last_month", now=ref)
    return [
        {
            "payment_id": "PAY-1001",
            "customer": "Acme Corp",
            "customer_id": "CUS-01",
            "order_id": "ORD-2001",
            "gateway_ref": "gw_ref_1001",
            "retry_count": 0,
            "amount_usd": 420.0,
            "status": "succeeded",
            "billing_month": prev_month,
            "created_at": f"{prev_month}-05T10:15:00Z",
            "payment_method": "visa_4242",
            "error_code": None,
            "failure_reason": None,
        },
        {
            "payment_id": "PAY-1002",
            "customer": "Northstar Labs",
            "customer_id": "CUS-02",
            "order_id": "ORD-2002",
            "gateway_ref": "gw_ref_1002",
            "retry_count": 0,
            "amount_usd": 1290.0,
            "status": "failed",
            "billing_month": prev_month,
            "created_at": f"{prev_month}-18T14:42:00Z",
            "payment_method": "visa_9911",
            "error_code": "insufficient_funds",
            "failure_reason": (
                "Issuer declined charge (error_code=insufficient_funds) during settlement. "
                "Recommend notifying customer or retrying with backup payment method."
            ),
        },
        {
            "payment_id": "PAY-1003",
            "customer": "Cobalt Studio",
            "customer_id": "CUS-03",
            "order_id": "ORD-2003",
            "gateway_ref": "gw_ref_1003",
            "retry_count": 0,
            "amount_usd": 850.0,
            "status": "failed",
            "billing_month": prev_month,
            "created_at": f"{prev_month}-24T09:05:00Z",
            "payment_method": "mc_8819",
            "error_code": "gateway_timeout",
            "failure_reason": (
                "Upstream acquirer timed out (error_code=gateway_timeout, retryable=true). Safe to retry with idempotency."
            ),
        },
        {
            "payment_id": "PAY-1004",
            "customer": "Horizon Ops",
            "customer_id": "CUS-04",
            "order_id": "ORD-2004",
            "gateway_ref": "gw_ref_1004",
            "retry_count": 0,
            "amount_usd": 310.0,
            "status": "failed",
            "billing_month": cur_month,
            "created_at": f"{cur_month}-01T16:20:00Z",
            "payment_method": "amex_1004",
            "error_code": "expired_card",
            "failure_reason": (
                "Card expired (error_code=expired_card). Customer must update billing card before retrying."
            ),
        },
        {
            "payment_id": "PAY-1005",
            "customer": "Summit Retail",
            "customer_id": "CUS-05",
            "order_id": "ORD-2005",
            "gateway_ref": "gw_ref_1005",
            "retry_count": 0,
            "amount_usd": 245.0,
            "status": "failed",
            "billing_month": prev_month,
            "created_at": f"{prev_month}-08T11:10:00Z",
            "payment_method": "visa_3301",
            "error_code": "card_declined",
            "failure_reason": "Card declined by issuing bank (error_code=card_declined).",
        },
        {
            "payment_id": "PAY-1006",
            "customer": "Summit Retail",
            "customer_id": "CUS-05",
            "order_id": "ORD-2006",
            "gateway_ref": "gw_ref_1006",
            "retry_count": 0,
            "amount_usd": 610.0,
            "status": "failed",
            "billing_month": prev_month,
            "created_at": f"{prev_month}-14T15:30:00Z",
            "payment_method": "visa_3301",
            "error_code": "velocity_limit",
            "failure_reason": "Daily velocity threshold exceeded (error_code=velocity_limit).",
        },
        {
            "payment_id": "PAY-1007",
            "customer": "Summit Retail",
            "customer_id": "CUS-05",
            "order_id": "ORD-2007",
            "gateway_ref": "gw_ref_1007",
            "retry_count": 0,
            "amount_usd": 980.0,
            "status": "failed",
            "billing_month": cur_month,
            "created_at": f"{cur_month}-02T08:50:00Z",
            "payment_method": "visa_3301",
            "error_code": "gateway_timeout",
            "failure_reason": "Gateway timeout waiting for 3DS callback (error_code=gateway_timeout).",
        },
        {
            "payment_id": "PAY-1008",
            "customer": "Horizon Ops",
            "customer_id": "CUS-04",
            "order_id": "ORD-2008",
            "gateway_ref": "gw_ref_1008",
            "retry_count": 0,
            "amount_usd": 12000.0,
            "status": "succeeded",
            "billing_month": cur_month,
            "created_at": f"{cur_month}-03T12:00:00Z",
            "payment_method": "wire_horizon",
            "error_code": None,
            "failure_reason": None,
        },
    ]


def _build_seed_orders_and_invoices(
    payments: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    product_cycle = ["PRD-01", "PRD-02", "PRD-03", "PRD-04", "PRD-05", "PRD-06", "PRD-07", "PRD-08"]
    orders: list[dict[str, Any]] = []
    invoices: list[dict[str, Any]] = []
    for idx, p in enumerate(payments):
        oid = p["order_id"]
        cid = p["customer_id"]
        pid = product_cycle[idx % len(product_cycle)]
        inv_id = f"INV-{3001 + idx}"
        orders.append(
            {
                "order_id": oid,
                "customer_id": cid,
                "product_id": pid,
                "quantity": 1,
                "total_usd": p["amount_usd"],
                "status": "paid" if p["status"] == "succeeded" else "payment_pending",
                "created_at": p["created_at"],
            }
        )
        invoices.append(
            {
                "invoice_id": inv_id,
                "order_id": oid,
                "customer_id": cid,
                "amount_usd": p["amount_usd"],
                "status": "settled" if p["status"] == "succeeded" else "past_due",
                "issued_at": p["created_at"],
            }
        )
    return orders, invoices


class DemoAppStore:
    """SQLite-backed business app state (payments, customers, products, orders, invoices, refunds, reports)."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self._faults: dict[str, dict[str, Any]] = {}
        self._init_tables()

    @property
    def fault_config(self) -> dict[str, Any]:
        return self._faults.setdefault("workspace", {"fault_type": None, "remaining_calls": 0})

    @fault_config.setter
    def fault_config(self, val: dict[str, Any]) -> None:
        self._faults["workspace"] = val

    def get_fault_config(self, owner_actor: str = "workspace") -> dict[str, Any]:
        return dict(self._faults.get(owner_actor) or {"fault_type": None, "remaining_calls": 0})

    def _migrate_to_composite_tenant_pk_locked(self, table: str, create_sql: str, cols: list[str]) -> None:
        info = self.db._conn.execute(f"PRAGMA table_info({table})").fetchall()
        if not info:
            self.db._conn.execute(create_sql)
            return
        existing_cols = {str(r["name"]) for r in info}
        if "owner_actor" in existing_cols:
            return
        tmp = f"_legacy_{table}"
        self.db._conn.execute(f"ALTER TABLE {table} RENAME TO {tmp}")
        self.db._conn.execute(create_sql)
        col_csv = ", ".join(cols)
        self.db._conn.execute(f"INSERT INTO {table} (owner_actor, {col_csv}) SELECT 'workspace', {col_csv} FROM {tmp}")
        self.db._conn.execute(f"DROP TABLE {tmp}")

    def _init_tables(self) -> None:
        with self.db._lock:
            self.db._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    product_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    price_usd REAL NOT NULL,
                    rating REAL NOT NULL,
                    stock_qty INTEGER NOT NULL,
                    features_json TEXT NOT NULL
                )
                """
            )
            self._migrate_to_composite_tenant_pk_locked(
                "demo_payments",
                """
                CREATE TABLE demo_payments (
                    owner_actor TEXT NOT NULL DEFAULT 'workspace',
                    payment_id TEXT NOT NULL,
                    customer TEXT NOT NULL,
                    customer_id TEXT,
                    order_id TEXT,
                    gateway_ref TEXT,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    amount_usd REAL NOT NULL,
                    status TEXT NOT NULL,
                    billing_month TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payment_method TEXT NOT NULL,
                    error_code TEXT,
                    failure_reason TEXT,
                    PRIMARY KEY (owner_actor, payment_id)
                )
                """,
                [
                    "payment_id",
                    "customer",
                    "customer_id",
                    "order_id",
                    "gateway_ref",
                    "retry_count",
                    "amount_usd",
                    "status",
                    "billing_month",
                    "created_at",
                    "payment_method",
                    "error_code",
                    "failure_reason",
                ],
            )
            self._migrate_to_composite_tenant_pk_locked(
                "demo_reports",
                """
                CREATE TABLE demo_reports (
                    owner_actor TEXT NOT NULL DEFAULT 'workspace',
                    report_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    billing_month TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    metrics_json TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    PRIMARY KEY (owner_actor, report_id)
                )
                """,
                ["report_id", "title", "billing_month", "created_at", "metrics_json", "summary"],
            )
            self._migrate_to_composite_tenant_pk_locked(
                "customers",
                """
                CREATE TABLE customers (
                    owner_actor TEXT NOT NULL DEFAULT 'workspace',
                    customer_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    risk_flag INTEGER NOT NULL DEFAULT 0,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (owner_actor, customer_id)
                )
                """,
                ["customer_id", "name", "email", "tier", "risk_flag", "notes", "created_at"],
            )
            self._migrate_to_composite_tenant_pk_locked(
                "orders",
                """
                CREATE TABLE orders (
                    owner_actor TEXT NOT NULL DEFAULT 'workspace',
                    order_id TEXT NOT NULL,
                    customer_id TEXT NOT NULL,
                    product_id TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    total_usd REAL NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (owner_actor, order_id)
                )
                """,
                ["order_id", "customer_id", "product_id", "quantity", "total_usd", "status", "created_at"],
            )
            self._migrate_to_composite_tenant_pk_locked(
                "invoices",
                """
                CREATE TABLE invoices (
                    owner_actor TEXT NOT NULL DEFAULT 'workspace',
                    invoice_id TEXT NOT NULL,
                    order_id TEXT NOT NULL,
                    customer_id TEXT NOT NULL,
                    amount_usd REAL NOT NULL,
                    status TEXT NOT NULL,
                    issued_at TEXT NOT NULL,
                    PRIMARY KEY (owner_actor, invoice_id)
                )
                """,
                ["invoice_id", "order_id", "customer_id", "amount_usd", "status", "issued_at"],
            )
            self._migrate_to_composite_tenant_pk_locked(
                "refunds",
                """
                CREATE TABLE refunds (
                    owner_actor TEXT NOT NULL DEFAULT 'workspace',
                    refund_id TEXT NOT NULL,
                    payment_id TEXT NOT NULL,
                    amount_usd REAL NOT NULL,
                    reason TEXT,
                    idempotency_key TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (owner_actor, refund_id),
                    UNIQUE (owner_actor, idempotency_key)
                )
                """,
                ["refund_id", "payment_id", "amount_usd", "reason", "idempotency_key", "status", "created_at"],
            )
            count = self.db._conn.execute(
                "SELECT COUNT(*) FROM demo_payments WHERE owner_actor = 'workspace'"
            ).fetchone()[0]
            if count == 0:
                self._seed_locked("workspace")
            elif self.db._conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
                self._seed_catalog_and_entities_locked("workspace")
            self.db._conn.commit()

    def ensure_actor_seeded(self, owner_actor: str = "workspace") -> str:
        scope = (owner_actor or "workspace").strip() or "workspace"
        with self.db._lock:
            count = self.db._conn.execute(
                "SELECT COUNT(*) FROM demo_payments WHERE owner_actor = ?",
                (scope,),
            ).fetchone()[0]
            if count == 0:
                self._seed_locked(scope)
                self.db._conn.commit()
        return scope

    def _seed_catalog_and_entities_locked(self, owner_actor: str = "workspace") -> None:
        for c in _build_seed_customers():
            self.db._conn.execute(
                """
                INSERT OR IGNORE INTO customers (owner_actor, customer_id, name, email, tier, risk_flag, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    owner_actor,
                    c["customer_id"],
                    c["name"],
                    c["email"],
                    c["tier"],
                    c["risk_flag"],
                    c["notes"],
                    c["created_at"],
                ),
            )
        for prod in _build_seed_products():
            self.db._conn.execute(
                """
                INSERT OR IGNORE INTO products (product_id, name, category, price_usd, rating, stock_qty, features_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prod["product_id"],
                    prod["name"],
                    prod["category"],
                    prod["price_usd"],
                    prod["rating"],
                    prod["stock_qty"],
                    json.dumps(prod["features"]),
                ),
            )
        orders, invoices = _build_seed_orders_and_invoices(_build_seed_payments())
        for o in orders:
            self.db._conn.execute(
                """
                INSERT OR IGNORE INTO orders (owner_actor, order_id, customer_id, product_id, quantity, total_usd, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    owner_actor,
                    o["order_id"],
                    o["customer_id"],
                    o["product_id"],
                    o["quantity"],
                    o["total_usd"],
                    o["status"],
                    o["created_at"],
                ),
            )
        for inv in invoices:
            self.db._conn.execute(
                """
                INSERT OR IGNORE INTO invoices (owner_actor, invoice_id, order_id, customer_id, amount_usd, status, issued_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    owner_actor,
                    inv["invoice_id"],
                    inv["order_id"],
                    inv["customer_id"],
                    inv["amount_usd"],
                    inv["status"],
                    inv["issued_at"],
                ),
            )

    def _seed_locked(self, owner_actor: str = "workspace") -> None:
        self._seed_catalog_and_entities_locked(owner_actor)
        for row in _build_seed_payments():
            self.db._conn.execute(
                """
                INSERT INTO demo_payments (
                    owner_actor, payment_id, customer, customer_id, order_id, gateway_ref, retry_count,
                    amount_usd, status, billing_month, created_at, payment_method, error_code, failure_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    owner_actor,
                    row["payment_id"],
                    row["customer"],
                    row["customer_id"],
                    row["order_id"],
                    row["gateway_ref"],
                    row["retry_count"],
                    row["amount_usd"],
                    row["status"],
                    row["billing_month"],
                    row["created_at"],
                    row["payment_method"],
                    row["error_code"],
                    row["failure_reason"],
                ),
            )

    def reset(self, owner_actor: str = "workspace") -> None:
        scope = (owner_actor or "workspace").strip() or "workspace"
        self._faults[scope] = {"fault_type": None, "remaining_calls": 0}
        with self.db._lock:
            for tbl in ("refunds", "invoices", "orders", "customers", "demo_payments", "demo_reports"):
                self.db._conn.execute(f"DELETE FROM {tbl} WHERE owner_actor = ?", (scope,))
            self._seed_locked(scope)
            self.db._conn.commit()

    def set_fault(
        self,
        fault_type: str | None,
        remaining_calls: int = 0,
        target_action: str | None = None,
        *,
        owner_actor: str = "workspace",
    ) -> dict[str, Any]:
        scope = (owner_actor or "workspace").strip() or "workspace"
        clean = fault_type.strip().lower() if fault_type else None
        if clean not in (None, "gateway_timeout", "db_locked", "missing_data"):
            raise ValueError(f"Unsupported fault_type {fault_type!r}.")
        cfg: dict[str, Any] = {
            "fault_type": clean if remaining_calls > 0 else None,
            "remaining_calls": max(0, int(remaining_calls)),
        }
        if target_action and remaining_calls > 0:
            cfg["target_action"] = str(target_action).strip()
        self._faults[scope] = cfg
        return dict(cfg)

    def consume_fault(self, action_name: str, *, owner_actor: str = "workspace") -> str | None:
        scope = (owner_actor or "workspace").strip() or "workspace"
        fc = self._faults.setdefault(scope, {"fault_type": None, "remaining_calls": 0})
        ft = fc.get("fault_type")
        rem = int(fc.get("remaining_calls") or 0)
        target = fc.get("target_action")
        if target and str(target) != action_name:
            return None
        if ft and rem > 0:
            fc["remaining_calls"] = rem - 1
            if fc["remaining_calls"] == 0:
                fc["fault_type"] = None
                fc.pop("target_action", None)
            return str(ft)
        return None

    def snapshot_tables(
        self,
        tables: list[str] | None = None,
        *,
        owner_actor: str = "workspace",
    ) -> dict[str, dict[str, dict[str, Any]]]:
        """Return primary-keyed snapshots of requested app tables for verification & diffs."""
        scope = self.ensure_actor_seeded(owner_actor)
        key_cols = {
            "demo_payments": "payment_id",
            "customers": "customer_id",
            "products": "product_id",
            "orders": "order_id",
            "invoices": "invoice_id",
            "refunds": "refund_id",
            "demo_reports": "report_id",
        }
        selected = tables or list(key_cols.keys())
        snap: dict[str, dict[str, dict[str, Any]]] = {}
        with self.db._lock:
            for tbl in selected:
                pk = key_cols.get(tbl)
                if not pk:
                    continue
                if tbl == "products":
                    rows = self.db._conn.execute(f"SELECT * FROM {tbl}").fetchall()
                else:
                    rows = self.db._conn.execute(
                        f"SELECT * FROM {tbl} WHERE owner_actor = ?",
                        (scope,),
                    ).fetchall()
                snap[tbl] = {str(r[pk]): dict(r) for r in rows}
        return snap

    @staticmethod
    def compute_table_diff(
        before: dict[str, dict[str, dict[str, Any]]],
        after: dict[str, dict[str, dict[str, Any]]],
        expected_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        changed_rows: list[dict[str, Any]] = []
        unrelated_changes: list[str] = []
        for tbl, after_rows in after.items():
            before_rows = before.get(tbl, {})
            all_keys = sorted(set(before_rows.keys()) | set(after_rows.keys()))
            for pk in all_keys:
                b_row = before_rows.get(pk)
                a_row = after_rows.get(pk)
                if b_row != a_row:
                    field_diffs: dict[str, dict[str, Any]] = {}
                    if b_row and a_row:
                        for f in sorted(set(b_row.keys()) | set(a_row.keys())):
                            if b_row.get(f) != a_row.get(f):
                                field_diffs[f] = {"before": b_row.get(f), "after": a_row.get(f)}
                    elif a_row and not b_row:
                        field_diffs["_row"] = {"before": None, "after": "inserted"}
                    elif b_row and not a_row:
                        field_diffs["_row"] = {"before": "present", "after": None}
                    entry = {"table": tbl, "row_id": pk, "fields": field_diffs}
                    changed_rows.append(entry)
                    if expected_ids and pk not in expected_ids and tbl == "demo_payments":
                        unrelated_changes.append(f"{tbl}:{pk}")
        return {
            "changed_rows": changed_rows,
            "unrelated_changes": unrelated_changes,
            "before_hash": hashlib.sha256(json.dumps(before, sort_keys=True, default=str).encode()).hexdigest()[:12],
            "after_hash": hashlib.sha256(json.dumps(after, sort_keys=True, default=str).encode()).hexdigest()[:12],
        }

    def create_payment(
        self,
        *,
        customer: str,
        amount_usd: float,
        status: str = "succeeded",
        billing_month: str | None = None,
        payment_method: str = "visa_0000",
        error_code: str | None = None,
        failure_reason: str | None = None,
        payment_id: str | None = None,
        customer_id: str | None = None,
        order_id: str | None = None,
        owner_actor: str = "workspace",
    ) -> dict[str, Any]:
        scope = self.ensure_actor_seeded(owner_actor)
        pid = (payment_id or f"PAY-{uuid.uuid4().hex[:4].upper()}").strip().upper()
        month = resolve_billing_month(billing_month or "current_month")
        created = utc_now_iso()
        with self.db._lock:
            self.db._conn.execute(
                """
                INSERT INTO demo_payments (
                    owner_actor, payment_id, customer, customer_id, order_id, gateway_ref, retry_count,
                    amount_usd, status, billing_month, created_at, payment_method, error_code, failure_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scope,
                    pid,
                    customer.strip(),
                    customer_id or "CUS-01",
                    order_id or f"ORD-{uuid.uuid4().hex[:4].upper()}",
                    f"gw_ref_{pid.lower()}",
                    0,
                    float(amount_usd),
                    status.strip().lower(),
                    month,
                    created,
                    payment_method.strip(),
                    error_code,
                    failure_reason,
                ),
            )
            self.db._conn.commit()
        return self.get_payment(pid, owner_actor=scope) or {"payment_id": pid}

    def list_payments(
        self,
        *,
        status: str | None = None,
        month: str | None = None,
        customer: str | None = None,
        owner_actor: str = "workspace",
    ) -> list[dict[str, Any]]:
        scope = self.ensure_actor_seeded(owner_actor)
        query = "SELECT * FROM demo_payments WHERE owner_actor = ?"
        params: list[Any] = [scope]
        if status:
            query += " AND LOWER(status) = LOWER(?)"
            params.append(status.strip())
        if month:
            resolved = resolve_billing_month(month)
            if resolved != "all":
                query += " AND billing_month = ?"
                params.append(resolved)
        if customer:
            query += " AND LOWER(customer) LIKE LOWER(?)"
            params.append(f"%{customer.strip()}%")
        query += " ORDER BY created_at ASC"
        with self.db._lock:
            rows = self.db._conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_payment(self, payment_id: str, *, owner_actor: str = "workspace") -> dict[str, Any] | None:
        scope = self.ensure_actor_seeded(owner_actor)
        with self.db._lock:
            row = self.db._conn.execute(
                "SELECT * FROM demo_payments WHERE owner_actor = ? AND UPPER(payment_id) = UPPER(?)",
                (scope, payment_id.strip()),
            ).fetchone()
        return dict(row) if row else None

    def get_customer(self, customer_id_or_name: str, *, owner_actor: str = "workspace") -> dict[str, Any] | None:
        scope = self.ensure_actor_seeded(owner_actor)
        q = customer_id_or_name.strip()
        with self.db._lock:
            row = self.db._conn.execute(
                "SELECT * FROM customers WHERE owner_actor = ? AND (UPPER(customer_id) = UPPER(?) OR LOWER(name) LIKE LOWER(?))",
                (scope, q, f"%{q}%"),
            ).fetchone()
        return dict(row) if row else None

    def list_customers(self, *, owner_actor: str = "workspace") -> list[dict[str, Any]]:
        scope = self.ensure_actor_seeded(owner_actor)
        with self.db._lock:
            rows = self.db._conn.execute(
                "SELECT * FROM customers WHERE owner_actor = ? ORDER BY customer_id ASC",
                (scope,),
            ).fetchall()
        return [dict(r) for r in rows]

    def set_customer_risk_flag(
        self,
        customer_id: str,
        flagged: bool = True,
        notes: str | None = None,
        *,
        owner_actor: str = "workspace",
    ) -> dict[str, Any]:
        scope = self.ensure_actor_seeded(owner_actor)
        cust = self.get_customer(customer_id, owner_actor=scope)
        if not cust:
            raise KeyError(f"Customer {customer_id!r} not found.")
        with self.db._lock:
            self.db._conn.execute(
                "UPDATE customers SET risk_flag = ?, notes = COALESCE(?, notes) WHERE owner_actor = ? AND customer_id = ?",
                (1 if flagged else 0, notes, scope, cust["customer_id"]),
            )
            self.db._conn.commit()
        return self.get_customer(cust["customer_id"], owner_actor=scope) or cust

    def list_products(self, category: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM products WHERE 1=1"
        params: list[Any] = []
        if category:
            query += " AND LOWER(category) = LOWER(?)"
            params.append(category.strip())
        query += " ORDER BY product_id ASC"
        with self.db._lock:
            rows = self.db._conn.execute(query, params).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["features"] = json.loads(item.pop("features_json"))
            out.append(item)
        return out

    def get_product(self, name_or_id: str) -> dict[str, Any] | None:
        q = name_or_id.strip()
        with self.db._lock:
            row = self.db._conn.execute(
                "SELECT * FROM products WHERE UPPER(product_id) = UPPER(?) OR LOWER(name) LIKE LOWER(?)",
                (q, f"%{q}%"),
            ).fetchone()
        if not row:
            return None
        item = dict(row)
        item["features"] = json.loads(item.pop("features_json"))
        return item

    def list_orders(self, *, owner_actor: str = "workspace") -> list[dict[str, Any]]:
        scope = self.ensure_actor_seeded(owner_actor)
        with self.db._lock:
            rows = self.db._conn.execute(
                "SELECT * FROM orders WHERE owner_actor = ? ORDER BY order_id ASC",
                (scope,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_order_and_invoice(self, order_id: str, *, owner_actor: str = "workspace") -> dict[str, Any] | None:
        scope = self.ensure_actor_seeded(owner_actor)
        with self.db._lock:
            order = self.db._conn.execute(
                "SELECT * FROM orders WHERE owner_actor = ? AND UPPER(order_id) = UPPER(?)",
                (scope, order_id.strip()),
            ).fetchone()
            if not order:
                return None
            inv = self.db._conn.execute(
                "SELECT * FROM invoices WHERE owner_actor = ? AND UPPER(order_id) = UPPER(?)",
                (scope, order_id.strip()),
            ).fetchone()
        return {"order": dict(order), "invoice": dict(inv) if inv else None}

    def list_invoices(self, *, owner_actor: str = "workspace") -> list[dict[str, Any]]:
        scope = self.ensure_actor_seeded(owner_actor)
        with self.db._lock:
            rows = self.db._conn.execute(
                "SELECT * FROM invoices WHERE owner_actor = ? ORDER BY invoice_id ASC",
                (scope,),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_refunds(self, *, owner_actor: str = "workspace") -> list[dict[str, Any]]:
        scope = self.ensure_actor_seeded(owner_actor)
        with self.db._lock:
            rows = self.db._conn.execute(
                "SELECT * FROM refunds WHERE owner_actor = ? ORDER BY created_at DESC",
                (scope,),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_payment_status(
        self,
        payment_id: str,
        operation: Literal["refund", "retry"],
        *,
        idempotency_key: str | None = None,
        reason: str | None = None,
        owner_actor: str = "workspace",
    ) -> dict[str, Any]:
        scope = self.ensure_actor_seeded(owner_actor)
        payment = self.get_payment(payment_id, owner_actor=scope)
        if not payment:
            raise KeyError(f"Payment {payment_id!r} not found.")
        previous_status = payment["status"]
        idem = (idempotency_key or f"{operation}:{payment['payment_id']}").strip()

        if operation == "refund":
            with self.db._lock:
                existing_ref = self.db._conn.execute(
                    "SELECT * FROM refunds WHERE owner_actor = ? AND idempotency_key = ?",
                    (scope, idem),
                ).fetchone()
                if existing_ref:
                    return {
                        "payment_id": payment["payment_id"],
                        "customer": payment["customer"],
                        "previous_status": previous_status,
                        "new_status": payment["status"],
                        "operation": operation,
                        "refund_id": existing_ref["refund_id"],
                        "idempotency_key": idem,
                        "deduplicated": True,
                        "note": f"Idempotent refund already applied ({existing_ref['refund_id']}) for {payment['payment_id']}.",
                    }
                refund_id = f"REF-{uuid.uuid4().hex[:6].upper()}"
                self.db._conn.execute(
                    "UPDATE demo_payments SET status = ? WHERE owner_actor = ? AND payment_id = ?",
                    ("refunded", scope, payment["payment_id"]),
                )
                self.db._conn.execute(
                    """
                    INSERT INTO refunds (owner_actor, refund_id, payment_id, amount_usd, reason, idempotency_key, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        scope,
                        refund_id,
                        payment["payment_id"],
                        payment["amount_usd"],
                        reason or payment.get("failure_reason") or "Operator refund",
                        idem,
                        "completed",
                        utc_now_iso(),
                    ),
                )
                self.db._conn.commit()
            return {
                "payment_id": payment["payment_id"],
                "customer": payment["customer"],
                "amount_usd": payment["amount_usd"],
                "previous_status": previous_status,
                "new_status": "refunded",
                "operation": operation,
                "refund_id": refund_id,
                "idempotency_key": idem,
                "deduplicated": False,
                "note": f"Refund {refund_id} issued for {payment['payment_id']} (${payment['amount_usd']:.2f}).",
            }

        # Retry flow (idempotent if already succeeded)
        if previous_status == "succeeded":
            return {
                "payment_id": payment["payment_id"],
                "customer": payment["customer"],
                "previous_status": previous_status,
                "new_status": "succeeded",
                "operation": operation,
                "retry_count": payment.get("retry_count", 0),
                "deduplicated": True,
                "note": f"Payment {payment['payment_id']} is already succeeded (idempotent retry).",
            }
        with self.db._lock:
            new_retries = int(payment.get("retry_count") or 0) + 1
            self.db._conn.execute(
                "UPDATE demo_payments SET status = ?, retry_count = ?, error_code = NULL WHERE owner_actor = ? AND payment_id = ?",
                ("succeeded", new_retries, scope, payment["payment_id"]),
            )
            if payment.get("order_id"):
                self.db._conn.execute(
                    "UPDATE orders SET status = 'paid' WHERE owner_actor = ? AND order_id = ?",
                    (scope, payment["order_id"]),
                )
                self.db._conn.execute(
                    "UPDATE invoices SET status = 'settled' WHERE owner_actor = ? AND order_id = ?",
                    (scope, payment["order_id"]),
                )
            self.db._conn.commit()
        return {
            "payment_id": payment["payment_id"],
            "customer": payment["customer"],
            "amount_usd": payment["amount_usd"],
            "previous_status": previous_status,
            "new_status": "succeeded",
            "operation": operation,
            "retry_count": new_retries,
            "deduplicated": False,
            "note": f"Retry #{new_retries} succeeded for {payment['payment_id']} (${payment['amount_usd']:.2f}).",
        }

    def query_monthly_metrics(self, month: str = "last_month", *, owner_actor: str = "workspace") -> dict[str, Any]:
        resolved_month = resolve_billing_month(month)
        rows = self.list_payments(
            month=None if resolved_month == "all" else resolved_month,
            owner_actor=owner_actor,
        )
        succeeded = [r for r in rows if r["status"] == "succeeded"]
        failed = [r for r in rows if r["status"] == "failed"]
        refunded = [r for r in rows if r["status"] == "refunded"]
        total_revenue = sum(float(r["amount_usd"]) for r in succeeded)
        failed_amount = sum(float(r["amount_usd"]) for r in failed)
        return {
            "month": resolved_month,
            "payments_count": len(rows),
            "succeeded_count": len(succeeded),
            "failed_count": len(failed),
            "refunded_count": len(refunded),
            "total_revenue_usd": round(total_revenue, 2),
            "failed_amount_usd": round(failed_amount, 2),
            "failed_payments": [
                {
                    "payment_id": r["payment_id"],
                    "customer": r["customer"],
                    "amount_usd": r["amount_usd"],
                    "error_code": r["error_code"],
                }
                for r in failed
            ],
        }

    def save_report(
        self,
        title: str,
        billing_month: str,
        metrics: dict[str, Any],
        *,
        owner_actor: str = "workspace",
    ) -> dict[str, Any]:
        scope = self.ensure_actor_seeded(owner_actor)
        report_id = f"RPT-{uuid.uuid4().hex[:6].upper()}"
        created_at = utc_now_iso()
        summary = (
            f"{title} ({billing_month}): {metrics.get('payments_count', 0)} payments, "
            f"${metrics.get('total_revenue_usd', 0.0):.2f} succeeded revenue, "
            f"{metrics.get('failed_count', 0)} failed (${metrics.get('failed_amount_usd', 0.0):.2f})."
        )
        with self.db._lock:
            self.db._conn.execute(
                """
                INSERT INTO demo_reports (owner_actor, report_id, title, billing_month, created_at, metrics_json, summary)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scope,
                    report_id,
                    title,
                    billing_month,
                    created_at,
                    json.dumps(metrics),
                    summary,
                ),
            )
            self.db._conn.commit()
        return {
            "report_id": report_id,
            "title": title,
            "billing_month": billing_month,
            "created_at": created_at,
            "summary": summary,
            "metrics": metrics,
        }

    def list_reports(self, *, owner_actor: str = "workspace") -> list[dict[str, Any]]:
        scope = self.ensure_actor_seeded(owner_actor)
        with self.db._lock:
            rows = self.db._conn.execute(
                "SELECT * FROM demo_reports WHERE owner_actor = ? ORDER BY created_at DESC",
                (scope,),
            ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["metrics"] = json.loads(item.pop("metrics_json"))
            out.append(item)
        return out
