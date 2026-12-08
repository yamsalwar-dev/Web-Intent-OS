"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import type { AuthUser, RunStatus } from "@/lib/types";
import { Badge } from "@/components/ui/badge";

export function BrandLogoMark({ running = false }: { running?: boolean }) {
  return (
    <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[#0B0F19] text-white shadow-[0_4px_12px_rgba(11,15,25,0.16),inset_0_1px_0_rgba(255,255,255,0.18)] transition-transform duration-200 group-hover:scale-105">
      <svg
        width="22"
        height="22"
        viewBox="0 0 36 36"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <circle
          cx="18"
          cy="18"
          r="14"
          strokeOpacity="0.45"
          strokeDasharray="22 10"
          className={cn("origin-center animate-[spin_11s_linear_infinite]", running && "animate-[spin_2.2s_linear_infinite]")}
        />
        <path d="M10 18h6l3-5 4 10 3-5h2" />
        <circle cx="10" cy="18" r="2" fill="currentColor" stroke="none" />
        <circle cx="28" cy="18" r="2" fill="currentColor" stroke="none" />
      </svg>
    </div>
  );
}

export function SiteHeader({
  subtitle = "Intent-native conversational workflows & live audit ledger",
  runState = "idle",
  currentUser,
  showLandingLinks = false,
  rightSlot,
}: {
  subtitle?: string;
  runState?: RunStatus | "idle";
  currentUser?: AuthUser | null;
  showLandingLinks?: boolean;
  rightSlot?: ReactNode;
}) {
  const isRunning = runState === "running";
  return (
    <header
      data-run-state={runState}
      className="sticky top-0 z-30 border-b border-slate-900/10 bg-white/90 backdrop-blur-md"
    >
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-5 py-3">
        <Link href="/" className="group flex items-center gap-3 text-inherit no-underline">
          <BrandLogoMark running={isRunning} />
          <div>
            <span className="block font-[family-name:var(--font-display)] text-[17px] font-bold tracking-[-0.025em] text-[#0B0F19]">
              BrowserFlow Studio
            </span>
            <p className="text-[11.5px] text-[#4E596E]">{subtitle}</p>
          </div>
        </Link>

        {showLandingLinks && (
          <nav className="hidden items-center gap-6 md:flex" aria-label="Primary navigation">
            <a href="#workflow-engine" className="text-[13px] font-semibold text-[#273043] hover:text-[#2563EB] transition-colors">
              Workflow Engine
            </a>
            <a href="#architecture" className="text-[13px] font-semibold text-[#273043] hover:text-[#2563EB] transition-colors">
              Safety &amp; Audit
            </a>
            <Link href="/demo" className="text-[13px] font-semibold text-[#273043] hover:text-[#2563EB] transition-colors">
              Business App State
            </Link>
          </nav>
        )}

        <div className="flex flex-wrap items-center gap-2.5">
          {rightSlot ? (
            rightSlot
          ) : currentUser ? (
            <>
              <Badge variant="emerald">
                <span className="h-1.5 w-1.5 rounded-full bg-[#10B981]" />
                {currentUser.full_name}
              </Badge>
              <Link
                href="/studio"
                className="inline-flex h-9 items-center rounded-lg bg-[#0B0F19] px-3.5 text-[13px] font-semibold text-white hover:bg-[#2563EB] transition-colors"
              >
                Launch Studio
              </Link>
            </>
          ) : (
            <>
              <Link
                href="/login?next=/studio"
                className="px-2.5 py-1.5 text-[13px] font-semibold text-[#273043] hover:text-[#2563EB]"
              >
                Sign in
              </Link>
              <Link
                href="/login?next=/studio"
                className="inline-flex h-9 items-center rounded-lg bg-[#0B0F19] px-3.5 text-[13px] font-semibold text-white hover:bg-[#2563EB] transition-colors"
              >
                Launch Studio
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
