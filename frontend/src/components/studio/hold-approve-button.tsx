"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useReducedMotion } from "motion/react";
import { cn } from "@/lib/utils";

export function HoldApproveButton({
  requiresHold,
  disabled,
  onApprove,
  className,
}: {
  requiresHold: boolean;
  disabled?: boolean;
  onApprove: () => void;
  className?: string;
}) {
  const prefersReduced = useReducedMotion();
  const [pct, setPct] = useState(0);
  const [holding, setHolding] = useState(false);
  const rafRef = useRef<number | null>(null);
  const startRef = useRef<number>(0);
  const doneRef = useRef<boolean>(false);

  const durationMs = 800;
  const shouldHold = requiresHold && !prefersReduced;

  const stopTimer = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    setHolding(false);
    if (!doneRef.current) setPct(0);
  }, []);

  useEffect(() => stopTimer, [stopTimer]);

  const finish = useCallback(() => {
    doneRef.current = true;
    setHolding(false);
    setPct(100);
    onApprove();
    window.setTimeout(() => {
      doneRef.current = false;
      setPct(0);
    }, 350);
  }, [onApprove]);

  const beginHold = () => {
    if (disabled) return;
    if (!shouldHold) {
      finish();
      return;
    }
    if (rafRef.current !== null) return;
    doneRef.current = false;
    setHolding(true);
    startRef.current = performance.now();

    const tick = (now: number) => {
      const next = Math.min(100, ((now - startRef.current) / durationMs) * 100);
      setPct(next);
      if (next >= 100) {
        rafRef.current = null;
        finish();
      } else {
        rafRef.current = requestAnimationFrame(tick);
      }
    };
    rafRef.current = requestAnimationFrame(tick);
  };

  const dashOffset = 44 * (1 - pct / 100);

  return (
    <button
      id="approve-action-btn"
      type="button"
      disabled={disabled}
      onPointerDown={beginHold}
      onPointerUp={stopTimer}
      onPointerLeave={stopTimer}
      onPointerCancel={stopTimer}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          beginHold();
        }
      }}
      onKeyUp={stopTimer}
      onClick={(e) => {
        if (e.detail === 0 && !doneRef.current && !disabled) {
          finish();
        }
      }}
      className={cn(
        "relative inline-flex h-8 items-center gap-2 overflow-hidden rounded-lg bg-[#2563EB] px-3 text-xs font-bold text-white shadow-xs transition-colors hover:bg-[#1D4ED8] select-none cursor-pointer disabled:pointer-events-none disabled:opacity-50",
        holding && "ring-2 ring-[#10B981]/50",
        className
      )}
    >
      <span
        aria-hidden="true"
        className="pointer-events-none absolute inset-y-0 left-0 bg-[#10B981]/50 transition-[width] duration-75"
        style={{ width: `${pct}%` }}
      />
      <svg className="relative z-10 h-4 w-4 -rotate-90" viewBox="0 0 18 18" aria-hidden="true">
        <circle
          cx="9"
          cy="9"
          r="7"
          fill="none"
          stroke="rgba(255,255,255,0.32)"
          strokeWidth="2.2"
        />
        <circle
          cx="9"
          cy="9"
          r="7"
          fill="none"
          stroke="#FFFFFF"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeDasharray="44"
          strokeDashoffset={dashOffset}
        />
      </svg>
      <span className="relative z-10">
        {shouldHold ? "Hold 0.8s to Approve" : "Approve This Action"}
      </span>
    </button>
  );
}
