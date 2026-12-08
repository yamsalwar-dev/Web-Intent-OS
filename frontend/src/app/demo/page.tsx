"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw, RotateCcw, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { qk, useDemoResetMutation, useDemoStateQuery } from "@/lib/queries";
import { SiteHeader } from "@/components/brand-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

function SimpleDataTable({
  rows,
  cols,
}: {
  rows: Array<Record<string, unknown>>;
  cols: string[];
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-900/10">
      <table className="w-full border-collapse text-left text-xs">
        <thead>
          <tr className="border-b border-slate-900/10 bg-[#F9FAFB]">
            {cols.map((col) => (
              <th key={col} className="px-3 py-2 font-mono text-[11px] font-semibold uppercase tracking-wide text-[#4E596E]">
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={cols.length} className="px-3 py-5 text-center text-[#4E596E]">
                No records found in this partition.
              </td>
            </tr>
          ) : (
            rows.map((row, i) => (
              <tr key={i} className="border-b border-slate-900/6 last:border-0 hover:bg-slate-50/80">
                {cols.map((col) => (
                  <td key={col} className="px-3 py-2 font-mono text-[11.5px] text-[#0B0F19]">
                    {String(row[col] ?? "")}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

export default function DemoAppPage() {
  const qc = useQueryClient();
  const { data: state, isLoading, error } = useDemoStateQuery();
  const resetMutation = useDemoResetMutation();

  const [customer, setCustomer] = useState("");
  const [amountUsd, setAmountUsd] = useState("480");
  const [status, setStatus] = useState<"failed" | "succeeded">("failed");
  const [month, setMonth] = useState("last_month");
  const [reason, setReason] = useState("Issuer declined charge during settlement");

  const [faultType, setFaultType] = useState("transient_timeout");
  const [faultCount, setFaultCount] = useState("1");

  const addPaymentMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/demo/payments", {
        method: "POST",
        body: JSON.stringify({
          customer: customer.trim(),
          amount_usd: Number(amountUsd),
          status,
          billing_month: month.trim() || "last_month",
          failure_reason: reason.trim() || null,
          error_code: status === "failed" ? "custom_decline" : null,
        }),
      }),
    onSuccess: () => {
      setCustomer("");
      qc.invalidateQueries({ queryKey: qk.demoState });
      qc.invalidateQueries({ queryKey: qk.starters });
    },
  });

  const faultMutation = useMutation({
    mutationFn: (payload: { fault_type: string | null; fail_next_n: number }) =>
      apiFetch("/api/demo/faults", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: qk.demoState });
    },
  });

  const handleAddPayment = (e: FormEvent) => {
    e.preventDefault();
    if (!customer.trim()) return;
    addPaymentMutation.mutate();
  };

  return (
    <>
      <SiteHeader
        subtitle="Real 7-table SQLite application state manipulated by App Actions & workflows"
        rightSlot={
          <div className="flex items-center gap-2">
            <Badge variant="emerald">Live SQLite Store</Badge>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => resetMutation.mutate()}
              disabled={resetMutation.isPending}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Workspace Data
            </Button>
            <Link
              href="/studio"
              className="inline-flex h-8 items-center rounded-md bg-[#0B0F19] px-3 text-xs font-semibold text-white hover:bg-[#2563EB]"
            >
              Open Studio
            </Link>
          </div>
        }
      />

      <main className="mx-auto flex w-full max-w-[1220px] flex-1 flex-col gap-6 px-6 py-7">
        {isLoading && (
          <Card>
            <CardContent className="flex items-center gap-2 py-8 text-sm text-[#4E596E]">
              <RefreshCw className="h-4 w-4 animate-spin" />
              Loading live SQLite tables...
            </CardContent>
          </Card>
        )}

        {error && (
          <div className="rounded-xl border border-[#B91C1C]/30 bg-[#FEF2F2] p-4 text-sm text-[#7F1D1D]">
            {error instanceof Error ? error.message : "Failed to load Business App State"}
          </div>
        )}

        {state && (
          <>
            <Card>
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
                <div>
                  <CardTitle>Business State Ledger</CardTitle>
                  <CardDescription>
                    Inspect live records isolated per authenticated account.
                  </CardDescription>
                </div>
                <Badge variant={state.faults?.fault_type ? "amber" : "default"}>
                  {state.faults?.fault_type
                    ? `Fault Active: ${state.faults.fault_type} (${state.faults.remaining ?? 0})`
                    : "Faults: Off"}
                </Badge>
              </CardHeader>
              <CardContent>
                <Tabs defaultValue="payments" className="w-full">
                  <TabsList className="mb-3 w-full flex-wrap justify-start">
                    <TabsTrigger value="payments">Payments ({state.payments.length})</TabsTrigger>
                    <TabsTrigger value="refunds">Refunds ({state.refunds.length})</TabsTrigger>
                    <TabsTrigger value="customers">Customers ({state.customers.length})</TabsTrigger>
                    <TabsTrigger value="products">Products ({state.products.length})</TabsTrigger>
                    <TabsTrigger value="orders">Orders ({state.orders.length})</TabsTrigger>
                    <TabsTrigger value="invoices">Invoices ({state.invoices.length})</TabsTrigger>
                    <TabsTrigger value="reports">Reports ({state.reports.length})</TabsTrigger>
                  </TabsList>

                  <TabsContent value="payments">
                    <SimpleDataTable
                      rows={state.payments}
                      cols={["payment_id", "customer", "amount_usd", "status", "billing_month", "error_code", "retry_count"]}
                    />
                  </TabsContent>
                  <TabsContent value="refunds">
                    <SimpleDataTable
                      rows={state.refunds}
                      cols={["refund_id", "payment_id", "amount_usd", "idempotency_key", "created_at"]}
                    />
                  </TabsContent>
                  <TabsContent value="customers">
                    <SimpleDataTable
                      rows={state.customers}
                      cols={["customer_id", "name", "email", "tier", "risk_flag"]}
                    />
                  </TabsContent>
                  <TabsContent value="products">
                    <SimpleDataTable
                      rows={state.products}
                      cols={["product_id", "name", "category", "price_usd", "rating", "stock_qty"]}
                    />
                  </TabsContent>
                  <TabsContent value="orders">
                    <SimpleDataTable
                      rows={state.orders}
                      cols={["order_id", "customer_id", "product_id", "total_usd", "status"]}
                    />
                  </TabsContent>
                  <TabsContent value="invoices">
                    <SimpleDataTable
                      rows={state.invoices}
                      cols={["invoice_id", "order_id", "amount_usd", "status", "due_date"]}
                    />
                  </TabsContent>
                  <TabsContent value="reports">
                    <SimpleDataTable
                      rows={state.reports}
                      cols={["report_id", "billing_month", "title", "created_at"]}
                    />
                  </TabsContent>
                </Tabs>

                {/* Add Sample Payment Form */}
                <form
                  onSubmit={handleAddPayment}
                  className="mt-5 grid grid-cols-1 gap-3 border-t border-slate-900/10 pt-4 sm:grid-cols-6"
                >
                  <div>
                    <label className="mb-1 block text-[11px] font-semibold text-[#4E596E]">Customer</label>
                    <Input value={customer} onChange={(e) => setCustomer(e.target.value)} placeholder="Acme Corp" required />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] font-semibold text-[#4E596E]">Amount USD</label>
                    <Input type="number" step="0.01" value={amountUsd} onChange={(e) => setAmountUsd(e.target.value)} required />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] font-semibold text-[#4E596E]">Status</label>
                    <select
                      value={status}
                      onChange={(e) => setStatus(e.target.value as "failed" | "succeeded")}
                      className="h-9 w-full rounded-lg border border-slate-900/15 bg-white px-2.5 text-xs"
                    >
                      <option value="failed">failed</option>
                      <option value="succeeded">succeeded</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] font-semibold text-[#4E596E]">Month</label>
                    <Input value={month} onChange={(e) => setMonth(e.target.value)} />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] font-semibold text-[#4E596E]">Failure Reason</label>
                    <Input value={reason} onChange={(e) => setReason(e.target.value)} />
                  </div>
                  <div className="flex items-end">
                    <Button type="submit" disabled={addPaymentMutation.isPending} className="w-full">
                      <Plus className="h-3.5 w-3.5" />
                      Add Payment
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>

            {/* Fault Injection Sandbox */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <ShieldAlert className="h-4 w-4 text-[#B45309]" />
                  Fault Injection Control
                </CardTitle>
                <CardDescription>
                  Deterministically inject transient execution faults to demonstrate the recovery ladder inside Studio.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-wrap items-end gap-3">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#4E596E]">Fault Type</label>
                  <select
                    value={faultType}
                    onChange={(e) => setFaultType(e.target.value)}
                    className="h-9 rounded-lg border border-slate-900/15 bg-white px-3 text-xs"
                  >
                    <option value="transient_timeout">transient_timeout</option>
                    <option value="schema_drift">schema_drift</option>
                    <option value="missing_precondition">missing_precondition</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#4E596E]">Next N Actions</label>
                  <Input
                    type="number"
                    min="0"
                    max="10"
                    value={faultCount}
                    onChange={(e) => setFaultCount(e.target.value)}
                    className="w-24"
                  />
                </div>
                <Button
                  variant="secondary"
                  onClick={() =>
                    faultMutation.mutate({
                      fault_type: faultType,
                      fail_next_n: Number(faultCount) || 1,
                    })
                  }
                  disabled={faultMutation.isPending}
                >
                  Arm Fault
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => faultMutation.mutate({ fault_type: null, fail_next_n: 0 })}
                  disabled={faultMutation.isPending}
                >
                  Clear Faults
                </Button>
              </CardContent>
            </Card>
          </>
        )}
      </main>
    </>
  );
}
