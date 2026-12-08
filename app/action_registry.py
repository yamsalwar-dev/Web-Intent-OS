from __future__ import annotations

import heapq
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from app.browser_adapter import BrowserStepOutcome
from app.demo_app import DemoAppStore
from app.models import Role
from app.security import AuthContext, workspace_scope_for_auth


@dataclass(frozen=True)
class AppAction:
    """Typed application/API action node usable in weighted shortest-path action-graph planning."""

    name: str
    title: str
    description: str
    requires_facts: frozenset[str]
    produces_facts: frozenset[str]
    required_fields: tuple[str, ...]
    is_consequential: bool
    allowed_roles: frozenset[Role]
    handler: Callable[[dict[str, Any], dict[str, Any], DemoAppStore], BrowserStepOutcome]
    cost: int = 1
    approval_reason: str | None = None
    category: Literal["read", "low_write", "consequential"] = "read"
    required_scope: str = "payments:read"
    constraints: dict[str, Any] = field(default_factory=dict)
    params_schema: dict[str, str] = field(default_factory=dict)
    postcondition: Callable[[dict[str, Any], BrowserStepOutcome, DemoAppStore], tuple[bool, str]] | None = None
    compensation_action: str | None = None
    idempotent: bool = True
    retryable: bool = True

    def __post_init__(self) -> None:
        if self.is_consequential and self.category == "read":
            object.__setattr__(self, "category", "consequential")


class ActionRegistry:
    """Registry of executable internal application actions with role checks and weighted Dijkstra planning."""

    def __init__(self, demo_store: DemoAppStore) -> None:
        self.demo_store = demo_store
        self._actions: dict[str, AppAction] = {}
        self._register_defaults()

    def register(self, action: AppAction) -> None:
        self._actions[action.name] = action

    def get(self, name: str) -> AppAction | None:
        return self._actions.get(name)

    def list_actions(self) -> list[dict[str, Any]]:
        return [
            {
                "name": a.name,
                "title": a.title,
                "description": a.description,
                "category": a.category,
                "required_scope": a.required_scope,
                "requires_facts": sorted(a.requires_facts),
                "produces_facts": sorted(a.produces_facts),
                "constraints": dict(a.constraints),
                "params_schema": dict(a.params_schema),
                "is_consequential": a.is_consequential,
                "compensation_action": a.compensation_action,
                "idempotent": a.idempotent,
                "allowed_roles": sorted(r.value for r in a.allowed_roles),
                "cost": a.cost,
            }
            for a in self._actions.values()
        ]

    def execute(
        self,
        action_name: str,
        params: dict[str, Any],
        context_facts: dict[str, Any],
        auth: AuthContext,
    ) -> BrowserStepOutcome:
        action = self._actions.get(action_name)
        if not action:
            return BrowserStepOutcome(
                success=False,
                summary=f"Unknown application action {action_name!r}.",
                error=f"Unknown application action: {action_name}",
                raw_status="error",
            )
        if auth.role not in action.allowed_roles:
            return BrowserStepOutcome(
                success=False,
                summary=f"Permission denied for action {action_name!r}.",
                error=f"Role '{auth.role.value}' is not authorized to execute '{action_name}'.",
                raw_status="error",
            )
        owner_actor = str(context_facts.get("owner_actor") or workspace_scope_for_auth(auth))
        fault = self.demo_store.consume_fault(action_name, owner_actor=owner_actor)
        if fault:
            retryable = fault in ("gateway_timeout", "db_locked")
            return BrowserStepOutcome(
                success=False,
                summary=f"Simulated {fault} while executing '{action_name}'.",
                error=f"Injected fault ({fault}) on {action_name}",
                raw_status=fault,
                extra={"fault_type": fault, "retryable": retryable},
            )
        merged_params = dict(params or {})
        merged_facts = dict(context_facts)
        merged_facts["owner_actor"] = owner_actor
        if merged_facts.get("idempotency_key") and "idempotency_key" not in merged_params:
            merged_params["idempotency_key"] = merged_facts["idempotency_key"]
        res = action.handler(merged_params, merged_facts, self.demo_store)
        context_facts.update({k: v for k, v in merged_facts.items() if k != "owner_actor"})
        return res

    def find_shortest_path(
        self,
        *,
        goal_facts: set[str],
        initial_facts: set[str],
        role: Role,
        exclude_actions: set[str] | None = None,
    ) -> list[AppAction]:
        """Weighted Dijkstra search selecting minimum-cost valid action sequence."""
        if goal_facts <= initial_facts:
            return []

        excluded = exclude_actions or set()
        eligible = sorted(
            (a for a in self._actions.values() if role in a.allowed_roles and a.name not in excluded),
            key=lambda a: (a.cost, a.name),
        )
        start_state = frozenset(initial_facts)
        pq: list[tuple[int, int, int, frozenset[str], tuple[AppAction, ...]]] = [(0, 0, 0, start_state, ())]
        best_cost: dict[frozenset[str], tuple[int, int]] = {start_state: (0, 0)}
        seq = 1

        while pq:
            cur_cost, cur_len, _tie, cur_facts, path = heapq.heappop(pq)
            if goal_facts <= cur_facts:
                return list(path)
            best_pair = best_cost.get(cur_facts)
            if best_pair is not None and (cur_cost, cur_len) > best_pair:
                continue
            for act in eligible:
                if act in path:
                    continue
                if act.requires_facts <= cur_facts:
                    nxt_facts = cur_facts | act.produces_facts
                    if nxt_facts == cur_facts:
                        continue
                    nxt_pair = (cur_cost + max(1, int(act.cost)), cur_len + 1)
                    prev_best = best_cost.get(nxt_facts)
                    if prev_best is None or nxt_pair < prev_best:
                        best_cost[nxt_facts] = nxt_pair
                        seq += 1
                        heapq.heappush(pq, (nxt_pair[0], nxt_pair[1], seq, nxt_facts, (*path, act)))

        return []

    def explain_path(
        self,
        *,
        chosen: list[AppAction],
        goal_facts: set[str],
        initial_facts: set[str],
        role: Role,
    ) -> dict[str, Any]:
        """Compute cost breakdown, alternative paths, skipped actions, and per-step rationale."""
        chosen_names = [a.name for a in chosen]
        total_cost = sum(int(a.cost) for a in chosen)

        alternatives: list[dict[str, Any]] = []
        seen_alts: set[tuple[str, ...]] = {tuple(chosen_names)}
        for act in chosen:
            alt = self.find_shortest_path(
                goal_facts=goal_facts,
                initial_facts=initial_facts,
                role=role,
                exclude_actions={act.name},
            )
            if alt:
                key = tuple(a.name for a in alt)
                if key not in seen_alts:
                    seen_alts.add(key)
                    alternatives.append(
                        {
                            "actions": list(key),
                            "total_cost": sum(int(a.cost) for a in alt),
                            "reason": f"Alternative when '{act.name}' is excluded.",
                        }
                    )
            if len(alternatives) >= 2:
                break

        skipped_steps: list[dict[str, str]] = []
        if initial_facts:
            for act in self._actions.values():
                if act.name not in chosen_names and act.category == "read" and (act.produces_facts & initial_facts):
                    if "list_" in act.name or (act.produces_facts <= initial_facts):
                        known = ", ".join(sorted(act.produces_facts & initial_facts))
                        skipped_steps.append(
                            {"action": act.name, "reason": f"Skipped because {known} was already provided."}
                        )

        step_reasons: list[dict[str, str]] = []
        for a in chosen:
            req = ", ".join(sorted(a.requires_facts)) or "none"
            prod = ", ".join(sorted(a.produces_facts))
            step_reasons.append(
                {
                    "action": a.name,
                    "reason": f"{a.title} (cost {a.cost}; needs [{req}] -> produces [{prod}]).",
                }
            )

        return {
            "chosen_path": chosen_names,
            "total_cost": total_cost,
            "alternatives": alternatives[:2],
            "skipped_steps": skipped_steps[:4],
            "step_reasons": step_reasons,
        }

    def build_dynamic_starters(
        self,
        *,
        owner_actor: str = "workspace",
        enable_browser_connector: bool = True,
    ) -> list[dict[str, Any]]:
        """Generate dynamic starter workflow prompts directly from live SQLite records and registered actions."""
        failed = self.demo_store.list_payments(status="failed", owner_actor=owner_actor)
        sample_failed = failed[0] if failed else None
        fail_pid = sample_failed["payment_id"] if sample_failed else "PAY-1002"
        fail_cust = sample_failed["customer"] if sample_failed else "billing customer"

        products = self.demo_store.list_products()
        top_three = [p["name"] for p in products[:3]]
        compare_phrase = ", ".join(top_three) if top_three else "catalog products"

        starters: list[dict[str, Any]] = [
            {
                "id": "investigate_payment",
                "title": "Investigate failed payment",
                "subtitle": f"Diagnose {fail_pid} ({fail_cust}) via the shortest read-only app action path.",
                "prompt": f"Find why payment {fail_pid} failed",
                "starting_url": "",
                "allowed_domains": "",
                "output_format": "markdown",
                "preview_role": None,
                "browser_only": False,
            },
            {
                "id": "monthly_report",
                "title": "Prepare monthly report",
                "subtitle": "Aggregate last month's billing metrics and persist a verified report.",
                "prompt": "Prepare a report using last month's data",
                "starting_url": "",
                "allowed_domains": "",
                "output_format": "table_and_summary",
                "preview_role": None,
                "browser_only": False,
            },
            {
                "id": "catalog_compare",
                "title": "Compare catalog products",
                "subtitle": f"Compare {compare_phrase} from live catalog state.",
                "prompt": f"Compare {compare_phrase} from the product catalog",
                "starting_url": "",
                "allowed_domains": "",
                "output_format": "table_and_summary",
                "preview_role": None,
                "browser_only": False,
            },
            {
                "id": "viewer_refund",
                "title": "Try a refund as viewer",
                "subtitle": f"Preview how step-level scope policy blocks refunding {fail_pid} as viewer.",
                "prompt": f"Refund payment {fail_pid}",
                "starting_url": "",
                "allowed_domains": "",
                "output_format": "markdown",
                "preview_role": "viewer",
                "browser_only": False,
            },
        ]
        if enable_browser_connector:
            first_prod = top_three[0] if top_three else "wireless headphones"
            starters.append(
                {
                    "id": "external_connector",
                    "title": "External connector (optional)",
                    "subtitle": f"Search {first_prod} on Amazon with allowlisted browser navigation.",
                    "prompt": (
                        f"Search for {first_prod} on Amazon, collect the top 3 results with current prices, "
                        "ratings, and exact product URLs, then recommend the best option. Do not sign up or purchase anything."
                    ),
                    "starting_url": "https://www.amazon.com",
                    "allowed_domains": "amazon.com, *.amazon.com",
                    "output_format": "table_and_summary",
                    "preview_role": None,
                    "browser_only": True,
                }
            )
        return starters

    def find_recovery_actions(self, failed_action_name: str, role: Role) -> list[AppAction]:
        """Find lowest-cost zero-precondition read actions producing facts needed by failed_action."""
        failed = self._actions.get(failed_action_name)
        if not failed or not failed.requires_facts:
            return []
        candidates = [
            a
            for a in self._actions.values()
            if a.name != failed_action_name
            and not a.is_consequential
            and role in a.allowed_roles
            and not a.requires_facts
            and (a.produces_facts & failed.requires_facts)
        ]
        candidates.sort(key=lambda a: (a.cost, a.name))
        return candidates

    def _register_defaults(self) -> None:
        self.register(
            AppAction(
                name="list_payments",
                title="Query payment records",
                description="List payments from the business app database filtered by status, month, or customer.",
                requires_facts=frozenset(),
                produces_facts=frozenset({"payment_list", "payment_id"}),
                required_fields=("payments", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_list_payments,
                cost=2,
                category="read",
                required_scope="payments:read",
                params_schema={"status": "optional string", "month": "optional string", "customer": "optional string"},
            )
        )
        self.register(
            AppAction(
                name="get_payment",
                title="Fetch payment record",
                description="Retrieve full payment fields, customer_id, and order_id for a payment ID.",
                requires_facts=frozenset({"payment_id"}),
                produces_facts=frozenset({"payment_record", "customer_id", "order_id"}),
                required_fields=("payment_id", "amount_usd", "status", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_get_payment,
                cost=1,
                category="read",
                required_scope="payments:read",
                params_schema={"payment_id": "string"},
            )
        )
        self.register(
            AppAction(
                name="inspect_payment_failure",
                title="Inspect payment failure diagnostics",
                description="Look up a specific payment record and return its gateway error code and failure reason.",
                requires_facts=frozenset({"payment_id"}),
                produces_facts=frozenset({"payment_failure_reason", "failure_diagnosis"}),
                required_fields=("payment_id", "status", "failure_reason", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_inspect_payment,
                cost=1,
                category="read",
                required_scope="payments:read",
                params_schema={"payment_id": "string"},
            )
        )
        self.register(
            AppAction(
                name="check_gateway_status",
                title="Check payment gateway status",
                description="Check live gateway reference status for a payment ID.",
                requires_facts=frozenset({"payment_id"}),
                produces_facts=frozenset({"gateway_status"}),
                required_fields=("payment_id", "gateway_ref", "gateway_status", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_check_gateway_status,
                cost=1,
                category="read",
                required_scope="payments:read",
                params_schema={"payment_id": "string"},
            )
        )
        self.register(
            AppAction(
                name="analyze_gateway_logs",
                title="Deep-scan gateway settlement logs",
                description="Expensive alternate diagnostics scan across gateway settlement logs producing failure diagnosis & gateway status.",
                requires_facts=frozenset({"payment_id"}),
                produces_facts=frozenset({"payment_failure_reason", "failure_diagnosis", "gateway_status"}),
                required_fields=("payment_id", "failure_reason", "gateway_status", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_analyze_gateway_logs,
                cost=4,
                category="read",
                required_scope="payments:read",
                params_schema={"payment_id": "string"},
            )
        )
        self.register(
            AppAction(
                name="get_customer",
                title="Get customer profile",
                description="Look up customer tier, risk flag, and billing contact details.",
                requires_facts=frozenset({"customer_id"}),
                produces_facts=frozenset({"customer_profile"}),
                required_fields=("customer_id", "name", "email", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_get_customer,
                cost=1,
                category="read",
                required_scope="customers:read",
                params_schema={"customer_id": "string"},
            )
        )
        self.register(
            AppAction(
                name="get_order",
                title="Get order and invoice record",
                description="Look up order line item and matching invoice status.",
                requires_facts=frozenset({"order_id"}),
                produces_facts=frozenset({"order_record", "invoice_record"}),
                required_fields=("order_id", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_get_order,
                cost=1,
                category="read",
                required_scope="orders:read",
                params_schema={"order_id": "string"},
            )
        )
        self.register(
            AppAction(
                name="retry_payment",
                title="Retry failed payment charge",
                description="Re-attempt settlement for a retryable failed payment with idempotency.",
                requires_facts=frozenset({"payment_id", "payment_failure_reason"}),
                produces_facts=frozenset({"payment_updated", "payment_retried"}),
                required_fields=("payment_id", "new_status", "source_urls"),
                is_consequential=True,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR}),
                handler=_handle_retry_payment,
                cost=2,
                approval_reason="Retrying a payment charges the customer card/method.",
                category="consequential",
                required_scope="payments:retry",
                params_schema={"payment_id": "string", "idempotency_key": "optional string"},
                postcondition=_post_retry_payment,
                idempotent=True,
            )
        )
        self.register(
            AppAction(
                name="refund_payment",
                title="Issue payment refund",
                description="Refund a payment and record an idempotent refund entry in the refunds ledger.",
                requires_facts=frozenset({"payment_id", "payment_failure_reason"}),
                produces_facts=frozenset({"payment_updated", "payment_refunded"}),
                required_fields=("payment_id", "new_status", "refund_id", "source_urls"),
                is_consequential=True,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR}),
                handler=_handle_refund_payment,
                cost=2,
                approval_reason="Issuing a refund mutates live billing state and creates a financial refund record.",
                category="consequential",
                required_scope="payments:refund",
                constraints={"max_operator_amount_usd": 5000.0},
                params_schema={"payment_id": "string", "idempotency_key": "optional string"},
                postcondition=_post_refund_payment,
                idempotent=True,
            )
        )
        self.register(
            AppAction(
                name="update_payment_status",
                title="Update payment state (refund or retry)",
                description="Mutate a payment record in the business app (issue refund or execute retry).",
                requires_facts=frozenset({"payment_id", "payment_failure_reason"}),
                produces_facts=frozenset({"payment_updated"}),
                required_fields=("payment_id", "new_status", "source_urls"),
                is_consequential=True,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR}),
                handler=_handle_update_payment,
                cost=3,
                approval_reason="Mutating a customer payment record (refund/retry) changes live billing state.",
                category="consequential",
                required_scope="payments:refund",
                constraints={"max_operator_amount_usd": 5000.0},
                postcondition=_post_update_payment,
                idempotent=True,
            )
        )
        self.register(
            AppAction(
                name="query_monthly_metrics",
                title="Query monthly billing metrics",
                description="Aggregate payments, revenue, and failures for the requested billing month.",
                requires_facts=frozenset(),
                produces_facts=frozenset({"monthly_metrics"}),
                required_fields=("month", "total_revenue_usd", "payments_count", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_query_metrics,
                cost=1,
                category="read",
                required_scope="reports:read",
                params_schema={"month": "string (last_month|current_month|YYYY-MM)"},
            )
        )
        self.register(
            AppAction(
                name="summarize_failure_breakdown",
                title="Deep failure-breakdown metrics aggregation",
                description="Higher-cost breakdown grouped by error code, producing monthly_metrics and failure_breakdown.",
                requires_facts=frozenset(),
                produces_facts=frozenset({"monthly_metrics", "failure_breakdown"}),
                required_fields=("month", "total_revenue_usd", "by_error_code", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_failure_breakdown,
                cost=3,
                category="read",
                required_scope="reports:read",
                params_schema={"month": "string"},
            )
        )
        self.register(
            AppAction(
                name="save_monthly_report",
                title="Generate and save monthly report",
                description="Persist a verified monthly report record to the business app reports table.",
                requires_facts=frozenset({"monthly_metrics"}),
                produces_facts=frozenset({"saved_report"}),
                required_fields=("report_id", "summary", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR}),
                handler=_handle_save_report,
                cost=1,
                category="low_write",
                required_scope="reports:write",
                postcondition=_post_save_report,
                idempotent=False,
            )
        )
        self.register(
            AppAction(
                name="export_report",
                title="Export formatted report payload",
                description="Export a saved report record as clean JSON/Markdown summary.",
                requires_facts=frozenset({"saved_report"}),
                produces_facts=frozenset({"exported_report"}),
                required_fields=("report_id", "summary", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_export_report,
                cost=1,
                category="read",
                required_scope="reports:read",
            )
        )
        self.register(
            AppAction(
                name="list_products",
                title="List catalog products",
                description="List products from the internal catalog (optionally filtered by category).",
                requires_facts=frozenset(),
                produces_facts=frozenset({"product_catalog"}),
                required_fields=("products", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_list_products,
                cost=1,
                category="read",
                required_scope="catalog:read",
                params_schema={"category": "optional string"},
            )
        )
        self.register(
            AppAction(
                name="get_product_details",
                title="Get product specification",
                description="Fetch price, rating, stock, and feature list for a named catalog product.",
                requires_facts=frozenset(),
                produces_facts=frozenset({"product_details"}),
                required_fields=("product_id", "name", "price_usd", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_get_product_details,
                cost=1,
                category="read",
                required_scope="catalog:read",
                params_schema={"product_name": "string"},
            )
        )
        self.register(
            AppAction(
                name="compare_products",
                title="Compare catalog products side-by-side",
                description="Compare selected catalog products on price, rating, stock, and key features.",
                requires_facts=frozenset({"product_catalog"}),
                produces_facts=frozenset({"product_comparison"}),
                required_fields=("compared_products", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR, Role.VIEWER}),
                handler=_handle_compare_products,
                cost=1,
                category="read",
                required_scope="catalog:read",
                params_schema={"product_names": "optional list[string]"},
            )
        )
        self.register(
            AppAction(
                name="flag_customer_for_review",
                title="Flag customer account for review",
                description="Mark customer risk_flag=1 for manual billing follow-up.",
                requires_facts=frozenset({"customer_id"}),
                produces_facts=frozenset({"customer_flagged"}),
                required_fields=("customer_id", "risk_flag", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR}),
                handler=_handle_flag_customer,
                cost=1,
                category="low_write",
                required_scope="customers:write",
                postcondition=_post_flag_customer,
                compensation_action="unflag_customer_review",
            )
        )
        self.register(
            AppAction(
                name="unflag_customer_review",
                title="Clear customer review flag (compensation)",
                description="Compensating write clearing customer risk_flag back to 0.",
                requires_facts=frozenset({"customer_id"}),
                produces_facts=frozenset({"customer_unflagged"}),
                required_fields=("customer_id", "risk_flag", "source_urls"),
                is_consequential=False,
                allowed_roles=frozenset({Role.OWNER, Role.OPERATOR}),
                handler=_handle_unflag_customer,
                cost=1,
                category="low_write",
                required_scope="customers:write",
            )
        )


def _owner(params: dict[str, Any] | None, context_facts: dict[str, Any] | None) -> str:
    return str((context_facts or {}).get("owner_actor") or (params or {}).get("_owner_actor") or "workspace")


def _handle_list_payments(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    status_filter = params.get("status")
    month_filter = params.get("month")
    customer_filter = params.get("customer")
    payments = store.list_payments(
        status=status_filter,
        month=month_filter,
        customer=customer_filter,
        owner_actor=_owner(params, context_facts),
    )
    if payments and "payment_id" not in context_facts:
        failed = next((p for p in payments if p["status"] == "failed"), payments[0])
        context_facts["payment_id"] = failed["payment_id"]
    return BrowserStepOutcome(
        success=True,
        summary=f"Retrieved {len(payments)} payment record(s) from business app state.",
        extracted_data={
            "payments": payments,
            "selected_payment_id": context_facts.get("payment_id"),
        },
        source_urls=["app://demo/payments"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_get_payment(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    payment_id = str(params.get("payment_id") or context_facts.get("payment_id") or "").strip()
    if not payment_id:
        return BrowserStepOutcome(
            success=False, summary="Missing payment_id.", error="Missing payment_id.", raw_status="error"
        )
    payment = store.get_payment(payment_id, owner_actor=_owner(params, context_facts))
    if not payment:
        return BrowserStepOutcome(
            success=False,
            summary=f"Payment {payment_id} not found.",
            error=f"Payment {payment_id!r} not found.",
            raw_status="error",
        )
    context_facts["payment_id"] = payment["payment_id"]
    if payment.get("customer_id"):
        context_facts["customer_id"] = payment["customer_id"]
    if payment.get("order_id"):
        context_facts["order_id"] = payment["order_id"]
    return BrowserStepOutcome(
        success=True,
        summary=f"Loaded payment {payment['payment_id']} (${payment['amount_usd']:.2f}, {payment['status']}).",
        extracted_data=payment,
        source_urls=[f"app://demo/payments/{payment['payment_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_inspect_payment(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    payment_id = str(params.get("payment_id") or context_facts.get("payment_id") or "").strip()
    if not payment_id:
        return BrowserStepOutcome(
            success=False,
            summary="No payment_id provided.",
            error="Missing payment_id for inspection.",
            raw_status="error",
        )
    payment = store.get_payment(payment_id, owner_actor=_owner(params, context_facts))
    if not payment:
        return BrowserStepOutcome(
            success=False,
            summary=f"Payment {payment_id} was not found in the database.",
            error=f"Payment {payment_id!r} not found.",
            raw_status="error",
        )
    reason = payment.get("failure_reason") or f"Payment status is '{payment['status']}' with no gateway failure."
    context_facts["payment_id"] = payment["payment_id"]
    if payment.get("customer_id"):
        context_facts["customer_id"] = payment["customer_id"]
    return BrowserStepOutcome(
        success=True,
        summary=f"{payment['payment_id']} ({payment['customer']}, ${payment['amount_usd']:.2f}) is '{payment['status']}': {reason}",
        extracted_data={
            "payment_id": payment["payment_id"],
            "customer": payment["customer"],
            "amount_usd": payment["amount_usd"],
            "status": payment["status"],
            "error_code": payment["error_code"] or "none",
            "failure_reason": reason,
        },
        source_urls=[f"app://demo/payments/{payment['payment_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_check_gateway_status(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    payment_id = str(params.get("payment_id") or context_facts.get("payment_id") or "").strip()
    payment = store.get_payment(payment_id, owner_actor=_owner(params, context_facts)) if payment_id else None
    if not payment:
        return BrowserStepOutcome(
            success=False,
            summary="Payment not found for gateway check.",
            error="Payment not found.",
            raw_status="error",
        )
    gw_status = "settled" if payment["status"] == "succeeded" else (payment.get("error_code") or payment["status"])
    return BrowserStepOutcome(
        success=True,
        summary=f"Gateway ref {payment.get('gateway_ref') or 'n/a'} status is '{gw_status}'.",
        extracted_data={
            "payment_id": payment["payment_id"],
            "gateway_ref": payment.get("gateway_ref") or "n/a",
            "gateway_status": gw_status,
            "retry_count": payment.get("retry_count", 0),
        },
        source_urls=[f"app://demo/payments/{payment['payment_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_analyze_gateway_logs(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    payment_id = str(params.get("payment_id") or context_facts.get("payment_id") or "").strip()
    payment = store.get_payment(payment_id, owner_actor=_owner(params, context_facts)) if payment_id else None
    if not payment:
        return BrowserStepOutcome(
            success=False, summary="Payment not found in gateway logs.", error="Payment not found.", raw_status="error"
        )
    reason = payment.get("failure_reason") or f"Settlement status: {payment['status']}"
    context_facts["payment_id"] = payment["payment_id"]
    return BrowserStepOutcome(
        success=True,
        summary=f"Gateway log scan for {payment['payment_id']} ({payment.get('gateway_ref')}): {reason}",
        extracted_data={
            "payment_id": payment["payment_id"],
            "gateway_ref": payment.get("gateway_ref") or "n/a",
            "gateway_status": payment.get("error_code") or payment["status"],
            "failure_reason": reason,
        },
        source_urls=[f"app://demo/payments/{payment['payment_id']}/logs"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_get_customer(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    cid = str(params.get("customer_id") or context_facts.get("customer_id") or params.get("customer") or "").strip()
    cust = store.get_customer(cid, owner_actor=_owner(params, context_facts)) if cid else None
    if not cust:
        return BrowserStepOutcome(
            success=False, summary=f"Customer {cid!r} not found.", error="Customer not found.", raw_status="error"
        )
    context_facts["customer_id"] = cust["customer_id"]
    return BrowserStepOutcome(
        success=True,
        summary=f"Loaded customer {cust['name']} ({cust['customer_id']}, tier={cust['tier']}).",
        extracted_data=cust,
        source_urls=[f"app://demo/customers/{cust['customer_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_get_order(params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore) -> BrowserStepOutcome:
    oid = str(params.get("order_id") or context_facts.get("order_id") or "").strip()
    bundle = store.get_order_and_invoice(oid, owner_actor=_owner(params, context_facts)) if oid else None
    if not bundle:
        return BrowserStepOutcome(
            success=False, summary=f"Order {oid!r} not found.", error="Order not found.", raw_status="error"
        )
    return BrowserStepOutcome(
        success=True,
        summary=f"Order {oid}: ${bundle['order']['total_usd']:.2f} ({bundle['order']['status']}).",
        extracted_data=bundle,
        source_urls=[f"app://demo/orders/{oid}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_refund_payment(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    payment_id = str(params.get("payment_id") or context_facts.get("payment_id") or "").strip()
    idem = str(params.get("idempotency_key") or f"refund:{payment_id}")
    try:
        res = store.update_payment_status(
            payment_id,
            "refund",
            idempotency_key=idem,
            reason=params.get("reason"),
            owner_actor=_owner(params, context_facts),
        )
    except KeyError as exc:
        return BrowserStepOutcome(success=False, summary=str(exc), error=str(exc), raw_status="error")
    return BrowserStepOutcome(
        success=True,
        summary=res["note"],
        extracted_data=res,
        source_urls=[f"app://demo/payments/{res['payment_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _post_refund_payment(params: dict[str, Any], outcome: BrowserStepOutcome, store: DemoAppStore) -> tuple[bool, str]:
    pid = str(outcome.extracted_data.get("payment_id") or params.get("payment_id") or "").strip()
    fresh = store.get_payment(pid, owner_actor=_owner(params, None)) if pid else None
    if not fresh or fresh["status"] != "refunded":
        return False, f"Postcondition failed: payment {pid!r} is not marked 'refunded' in DB."
    return True, f"Verified DB state: {pid} status is 'refunded'."


def _handle_retry_payment(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    payment_id = str(params.get("payment_id") or context_facts.get("payment_id") or "").strip()
    idem = str(params.get("idempotency_key") or f"retry:{payment_id}")
    try:
        res = store.update_payment_status(
            payment_id,
            "retry",
            idempotency_key=idem,
            owner_actor=_owner(params, context_facts),
        )
    except KeyError as exc:
        return BrowserStepOutcome(success=False, summary=str(exc), error=str(exc), raw_status="error")
    return BrowserStepOutcome(
        success=True,
        summary=res["note"],
        extracted_data=res,
        source_urls=[f"app://demo/payments/{res['payment_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _post_retry_payment(params: dict[str, Any], outcome: BrowserStepOutcome, store: DemoAppStore) -> tuple[bool, str]:
    pid = str(outcome.extracted_data.get("payment_id") or params.get("payment_id") or "").strip()
    fresh = store.get_payment(pid, owner_actor=_owner(params, None)) if pid else None
    if not fresh or fresh["status"] != "succeeded":
        return False, f"Postcondition failed: payment {pid!r} did not transition to 'succeeded'."
    return True, f"Verified DB state: {pid} status is 'succeeded'."


def _handle_update_payment(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    payment_id = str(params.get("payment_id") or context_facts.get("payment_id") or "").strip()
    op_raw = str(params.get("operation") or "refund").lower()
    operation: Literal["refund", "retry"] = "retry" if op_raw == "retry" else "refund"
    idem = str(params.get("idempotency_key") or f"{operation}:{payment_id}")
    try:
        res = store.update_payment_status(
            payment_id,
            operation,
            idempotency_key=idem,
            owner_actor=_owner(params, context_facts),
        )
    except KeyError as exc:
        return BrowserStepOutcome(success=False, summary=str(exc), error=str(exc), raw_status="error")
    return BrowserStepOutcome(
        success=True,
        summary=res["note"],
        extracted_data=res,
        source_urls=[f"app://demo/payments/{res['payment_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _post_update_payment(params: dict[str, Any], outcome: BrowserStepOutcome, store: DemoAppStore) -> tuple[bool, str]:
    pid = str(outcome.extracted_data.get("payment_id") or params.get("payment_id") or "").strip()
    expected = str(outcome.extracted_data.get("new_status") or "")
    fresh = store.get_payment(pid, owner_actor=_owner(params, None)) if pid else None
    if not fresh or (expected and fresh["status"] != expected):
        return False, f"Postcondition failed: payment {pid!r} status does not match {expected!r}."
    return True, f"Verified DB state: {pid} status is '{fresh['status']}'."


def _handle_query_metrics(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    month = str(params.get("month") or "last_month")
    metrics = store.query_monthly_metrics(month=month, owner_actor=_owner(params, context_facts))
    context_facts["monthly_metrics"] = metrics
    return BrowserStepOutcome(
        success=True,
        summary=(
            f"Queried metrics for {metrics['month']}: {metrics['payments_count']} payments, "
            f"${metrics['total_revenue_usd']:.2f} succeeded, {metrics['failed_count']} failed."
        ),
        extracted_data=metrics,
        source_urls=[f"app://demo/metrics/{metrics['month']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_failure_breakdown(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    month = str(params.get("month") or "last_month")
    metrics = store.query_monthly_metrics(month=month, owner_actor=_owner(params, context_facts))
    by_code: dict[str, int] = {}
    for fp in metrics.get("failed_payments", []):
        code = str(fp.get("error_code") or "unknown")
        by_code[code] = by_code.get(code, 0) + 1
    metrics_with_breakdown = {**metrics, "by_error_code": by_code}
    context_facts["monthly_metrics"] = metrics_with_breakdown
    return BrowserStepOutcome(
        success=True,
        summary=f"Aggregated failure breakdown for {metrics['month']}: {by_code or 'no failures'}.",
        extracted_data=metrics_with_breakdown,
        source_urls=[f"app://demo/metrics/{metrics['month']}/failures"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_save_report(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    scope = _owner(params, context_facts)
    metrics = context_facts.get("monthly_metrics")
    if not isinstance(metrics, dict):
        metrics = store.query_monthly_metrics(str(params.get("month") or "last_month"), owner_actor=scope)
    title = str(params.get("title") or "Monthly Billing & Failure Report")
    month = str(metrics.get("month") or params.get("month") or "2026-11")
    report = store.save_report(title=title, billing_month=month, metrics=metrics, owner_actor=scope)
    context_facts["saved_report"] = report
    return BrowserStepOutcome(
        success=True,
        summary=report["summary"],
        extracted_data=report,
        source_urls=[f"app://demo/reports/{report['report_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _post_save_report(params: dict[str, Any], outcome: BrowserStepOutcome, store: DemoAppStore) -> tuple[bool, str]:
    rid = str(outcome.extracted_data.get("report_id") or "")
    reports = store.list_reports(owner_actor=_owner(params, None))
    if not any(r["report_id"] == rid for r in reports):
        return False, f"Postcondition failed: report {rid!r} not found in demo_reports."
    return True, f"Verified report {rid} persisted in demo_reports."


def _handle_export_report(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    rep = context_facts.get("saved_report")
    if not isinstance(rep, dict):
        reports = store.list_reports(owner_actor=_owner(params, context_facts))
        rep = reports[0] if reports else None
    if not rep:
        return BrowserStepOutcome(
            success=False, summary="No report available to export.", error="No saved report.", raw_status="error"
        )
    return BrowserStepOutcome(
        success=True,
        summary=f"Exported report {rep['report_id']}: {rep['summary']}",
        extracted_data={"report_id": rep["report_id"], "summary": rep["summary"], "metrics": rep.get("metrics", {})},
        source_urls=[f"app://demo/reports/{rep['report_id']}/export"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_list_products(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    cat = params.get("category")
    products = store.list_products(category=cat)
    context_facts["product_catalog"] = products
    return BrowserStepOutcome(
        success=True,
        summary=f"Loaded {len(products)} catalog product(s).",
        extracted_data={
            "products": [
                {"product_id": p["product_id"], "name": p["name"], "price_usd": p["price_usd"]} for p in products
            ]
        },
        source_urls=["app://demo/products"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_get_product_details(
    params: dict[str, Any], _context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    q = str(params.get("product_name") or params.get("product_id") or "").strip()
    prod = store.get_product(q) if q else None
    if not prod:
        return BrowserStepOutcome(
            success=False, summary=f"Product {q!r} not found.", error="Product not found.", raw_status="error"
        )
    return BrowserStepOutcome(
        success=True,
        summary=f"{prod['name']} — ${prod['price_usd']:.2f} ({prod['rating']}★, {prod['stock_qty']} in stock).",
        extracted_data=prod,
        source_urls=[f"app://demo/products/{prod['product_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_compare_products(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    requested = params.get("product_names") or []
    all_prods = context_facts.get("product_catalog") or store.list_products()
    if requested:
        req_low = [str(n).lower() for n in requested]
        selected = [p for p in all_prods if any(r in p["name"].lower() for r in req_low)]
    else:
        selected = [p for p in all_prods if p["category"] == "Headphones"][:3] or all_prods[:3]
    summary_names = ", ".join(f"{p['name']} (${p['price_usd']:.0f})" for p in selected)
    return BrowserStepOutcome(
        success=True,
        summary=f"Compared {len(selected)} catalog products: {summary_names}.",
        extracted_data={
            "compared_products": selected,
            "best_rated": max(selected, key=lambda p: p["rating"])["name"] if selected else "none",
            "lowest_price": min(selected, key=lambda p: p["price_usd"])["name"] if selected else "none",
        },
        source_urls=[f"app://demo/products/{p['product_id']}" for p in selected] or ["app://demo/products"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _handle_flag_customer(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    cid = str(params.get("customer_id") or context_facts.get("customer_id") or "").strip()
    try:
        updated = store.set_customer_risk_flag(
            cid,
            True,
            notes=params.get("notes"),
            owner_actor=_owner(params, context_facts),
        )
    except KeyError as exc:
        return BrowserStepOutcome(success=False, summary=str(exc), error=str(exc), raw_status="error")
    return BrowserStepOutcome(
        success=True,
        summary=f"Flagged customer {updated['name']} ({updated['customer_id']}) for review.",
        extracted_data={
            "customer_id": updated["customer_id"],
            "name": updated["name"],
            "risk_flag": updated["risk_flag"],
        },
        source_urls=[f"app://demo/customers/{updated['customer_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )


def _post_flag_customer(params: dict[str, Any], outcome: BrowserStepOutcome, store: DemoAppStore) -> tuple[bool, str]:
    cid = str(outcome.extracted_data.get("customer_id") or params.get("customer_id") or "")
    cust = store.get_customer(cid, owner_actor=_owner(params, None)) if cid else None
    if not cust or int(cust.get("risk_flag") or 0) != 1:
        return False, f"Postcondition failed: customer {cid!r} risk_flag is not 1."
    return True, f"Verified customer {cid} risk_flag == 1."


def _handle_unflag_customer(
    params: dict[str, Any], context_facts: dict[str, Any], store: DemoAppStore
) -> BrowserStepOutcome:
    cid = str(params.get("customer_id") or context_facts.get("customer_id") or "").strip()
    try:
        updated = store.set_customer_risk_flag(
            cid,
            False,
            notes="Risk flag cleared via compensation.",
            owner_actor=_owner(params, context_facts),
        )
    except KeyError as exc:
        return BrowserStepOutcome(success=False, summary=str(exc), error=str(exc), raw_status="error")
    return BrowserStepOutcome(
        success=True,
        summary=f"Cleared risk flag on customer {updated['customer_id']}.",
        extracted_data={"customer_id": updated["customer_id"], "risk_flag": updated["risk_flag"]},
        source_urls=[f"app://demo/customers/{updated['customer_id']}"],
        domains_visited=["app:demo"],
        browser_session_id="app-runtime",
        agent_steps_taken=1,
    )
