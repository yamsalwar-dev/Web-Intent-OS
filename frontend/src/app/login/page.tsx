"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Eye, EyeOff, Lock, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { qk } from "@/lib/queries";
import { SiteHeader } from "@/components/brand-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const qc = useQueryClient();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);

  const loginMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ token?: string; user?: unknown }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), password }),
      }),
    onSuccess: (data) => {
      if (data.token && typeof window !== "undefined") {
        window.localStorage.setItem("workflow_auth_token", data.token);
      }
      qc.invalidateQueries({ queryKey: qk.me });
      qc.invalidateQueries({ queryKey: qk.config });
      const nextParam = searchParams.get("next") || "";
      const target = nextParam.startsWith("/") && !nextParam.startsWith("//") ? nextParam : "/studio";
      router.push(target);
      router.refresh();
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    loginMutation.mutate();
  };

  return (
    <main className="mx-auto grid w-full max-w-[1040px] flex-1 items-start gap-8 px-6 py-12 md:grid-cols-2">
      <section className="py-2">
        <span className="font-mono text-[11px] font-bold uppercase tracking-widest text-[#2563EB]">
          WORKSPACE AUTHENTICATION
        </span>
        <h1 className="mt-2 font-[family-name:var(--font-display)] text-[clamp(1.85rem,3vw,2.5rem)] font-bold leading-tight tracking-[-0.03em] text-[#0B0F19]">
          Sign in to orchestrate intent-driven workflows.
        </h1>
        <p className="mt-3 text-sm leading-relaxed text-[#273043]">
          Access your isolated operator workspace, inspect proposed action graphs, approve mutations,
          and verify tamper-evident SQLite execution trails.
        </p>

        <div className="mt-6 flex flex-col gap-3">
          <div className="rounded-xl border border-slate-900/10 bg-white p-4 shadow-xs">
            <div className="flex items-center gap-2 font-semibold text-[#0B0F19]">
              <ShieldCheck className="h-4 w-4 text-[#2563EB]" />
              Per-User Workspace Isolation
            </div>
            <p className="mt-1 text-xs text-[#4E596E]">
              Every account gets an isolated threads, runs, audit log, and 7-table business ledger partition.
            </p>
          </div>
          <div className="rounded-xl border border-slate-900/10 bg-white p-4 shadow-xs">
            <div className="flex items-center gap-2 font-semibold text-[#0B0F19]">
              <Lock className="h-4 w-4 text-[#047857]" />
              CSRF &amp; Scrypt Protection
            </div>
            <p className="mt-1 text-xs text-[#4E596E]">
              HttpOnly session cookies, double-submit CSRF tokens, and salted scrypt key derivation.
            </p>
          </div>
        </div>
      </section>

      <Card className="border-slate-900/12">
        <CardHeader>
          <CardTitle>Sign In</CardTitle>
          <CardDescription>Enter your operator credentials to launch Studio.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="login-email" className="text-xs font-semibold text-[#273043]">
                Email Address
              </label>
              <Input
                id="login-email"
                type="email"
                placeholder="operator@company.com"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <label htmlFor="login-password" className="text-xs font-semibold text-[#273043]">
                Password
              </label>
              <div className="relative">
                <Input
                  id="login-password"
                  type={showPw ? "text" : "password"}
                  placeholder="Enter password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="pr-10"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPw((v) => !v)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#4E596E] hover:text-[#0B0F19] cursor-pointer"
                  aria-label="Toggle password visibility"
                >
                  {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {loginMutation.isError && (
              <div className="rounded-lg border border-[#B91C1C]/30 bg-[#FEF2F2] px-3 py-2 text-xs font-medium text-[#7F1D1D]">
                {loginMutation.error.message}
              </div>
            )}

            <Button
              id="login-submit-btn"
              type="submit"
              variant="obsidian"
              size="lg"
              disabled={loginMutation.isPending}
              className="w-full"
            >
              {loginMutation.isPending ? "Signing in..." : "Sign In & Enter Studio"}
              <ArrowRight className="h-4 w-4" />
            </Button>

            <p className="text-center text-xs text-[#4E596E]">
              Need an operator workspace?{" "}
              <Link href="/register" className="font-semibold text-[#2563EB] hover:underline">
                Create Account
              </Link>
            </p>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}

export default function LoginPage() {
  return (
    <>
      <SiteHeader
        subtitle="Operator sign-in"
        rightSlot={
          <div className="flex items-center gap-2">
            <Link
              href="/"
              className="inline-flex h-8 items-center rounded-lg px-3 text-xs font-semibold text-[#4E596E] hover:bg-slate-900/5 hover:text-[#0B0F19]"
            >
              Home
            </Link>
            <Link
              href="/register"
              className="inline-flex h-8 items-center rounded-lg border border-slate-900/15 bg-white px-3 text-xs font-semibold text-[#0B0F19] hover:bg-[#F9FAFB]"
            >
              Create Account
            </Link>
          </div>
        }
      />
      <Suspense fallback={<div className="p-10 text-center text-sm text-[#4E596E]">Loading sign-in...</div>}>
        <LoginFormContent />
      </Suspense>
    </>
  );
}
