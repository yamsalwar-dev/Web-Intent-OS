"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import {
  motion,
  useMotionValue,
  useReducedMotion,
  useScroll,
  useSpring,
} from "motion/react";
import { ArrowRight, CheckCircle2, Play, ShieldAlert } from "lucide-react";
import type { AuthUser } from "@/lib/types";
import { useConfigQuery, useMeQuery } from "@/lib/queries";
import { SiteHeader } from "@/components/brand-header";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

const HERO_WORDS = [
  { text: "Express", accent: false },
  { text: "the", accent: false },
  { text: "goal.", accent: false },
  { text: "Inspect", accent: false },
  { text: "the", accent: false },
  { text: "flowchart.", accent: false },
  { text: "Approve", accent: true },
  { text: "every", accent: true },
  { text: "action.", accent: true },
];

const HERO_SPRING = { type: "spring" as const, stiffness: 140, damping: 18 };
const SNAPPY = { type: "spring" as const, stiffness: 300, damping: 25 };

type SimPhase = "idle" | "routing" | "awaiting_approval" | "verifying" | "verified";

function BentoCard({
  index,
  title,
  description,
  wide = false,
}: {
  index: string;
  title: string;
  description: string;
  wide?: boolean;
}) {
  const prefersReduced = useReducedMotion();
  const cardRef = useRef<HTMLElement | null>(null);
  const [spot, setSpot] = useState({ x: 50, y: 50, hovered: false });
  const rotX = useMotionValue(0);
  const rotY = useMotionValue(0);
  const sRotX = useSpring(rotX, { stiffness: 260, damping: 24 });
  const sRotY = useSpring(rotY, { stiffness: 260, damping: 24 });

  const handleMove = (e: ReactPointerEvent<HTMLElement>) => {
    const el = cardRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const px = e.clientX - r.left;
    const py = e.clientY - r.top;
    setSpot({ x: px, y: py, hovered: true });
    if (!prefersReduced) {
      rotY.set(((px / Math.max(r.width, 1)) - 0.5) * 6);
      rotX.set(((py / Math.max(r.height, 1)) - 0.5) * -6);
    }
  };

  return (
    <motion.article
      ref={cardRef}
      onPointerMove={handleMove}
      onPointerLeave={() => {
        setSpot((s) => ({ ...s, hovered: false }));
        rotX.set(0);
        rotY.set(0);
      }}
      initial={prefersReduced ? false : { opacity: 0.25, y: 20 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-40px" }}
      transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
      style={
        prefersReduced
          ? undefined
          : {
              transformPerspective: 920,
              rotateX: sRotX,
              rotateY: sRotY,
            }
      }
      className={cn(
        "group relative overflow-hidden rounded-xl border border-slate-900/10 bg-white p-6 shadow-[0_1px_2px_rgba(11,15,25,0.04),0_8px_24px_-10px_rgba(11,15,25,0.08),inset_0_1px_0_rgba(255,255,255,0.92)] transition-colors hover:border-[#2563EB]/35",
        wide && "md:col-span-2"
      )}
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 transition-opacity duration-200"
        style={{
          opacity: spot.hovered ? 1 : 0,
          background: `radial-gradient(280px circle at ${spot.x}px ${spot.y}px, rgba(37, 99, 235, 0.085), transparent 70%)`,
        }}
      />
      <div
        aria-hidden="true"
        className="absolute left-0 top-0 h-[2px] w-full origin-left scale-x-0 bg-[#2563EB] transition-transform duration-300 group-hover:scale-x-100"
      />
      <div className="relative z-10 flex items-center justify-between gap-2 pb-2">
        <span className="font-mono text-[11px] font-bold tracking-widest text-[#2563EB]">
          MODULE // {index}
        </span>
      </div>
      <h3 className="relative z-10 mb-2 font-[family-name:var(--font-display)] text-lg font-bold tracking-[-0.02em] text-[#0B0F19]">
        {title}
      </h3>
      <p className="relative z-10 text-[13.5px] leading-relaxed text-[#273043]">
        {description}
      </p>
    </motion.article>
  );
}

export function LandingView({
  initialUser,
  initialActionsCount,
  initialRunsCount,
}: {
  initialUser: AuthUser | null;
  initialActionsCount: number;
  initialRunsCount: number;
}) {
  const prefersReduced = useReducedMotion();
  const { data: meData } = useMeQuery();
  useConfigQuery();

  const currentUser = meData?.user ?? initialUser;
  const studioHref = currentUser ? "/studio" : "/login?next=/studio";

  const { scrollYProgress } = useScroll();
  const scrollScale = useSpring(scrollYProgress, { stiffness: 180, damping: 28 });

  // Magnetic button physics
  const magRef = useRef<HTMLAnchorElement | null>(null);
  const magX = useMotionValue(0);
  const magY = useMotionValue(0);
  const sMagX = useSpring(magX, { stiffness: 320, damping: 22 });
  const sMagY = useSpring(magY, { stiffness: 320, damping: 22 });

  // Playable Interactive Flowchart Simulator State
  const [simPhase, setSimPhase] = useState<SimPhase>(
    prefersReduced ? "awaiting_approval" : "idle"
  );
  const [coords, setCoords] = useState({ x: 42, y: 118 });
  const timerRef = useRef<number[]>([]);

  const clearTimers = () => {
    timerRef.current.forEach((id) => window.clearTimeout(id));
    timerRef.current = [];
  };

  const runSimulation = () => {
    clearTimers();
    setSimPhase("routing");
    timerRef.current.push(
      window.setTimeout(() => {
        setSimPhase("awaiting_approval");
      }, 900)
    );
  };

  const approveMutation = () => {
    if (simPhase !== "awaiting_approval" && simPhase !== "idle") return;
    clearTimers();
    setSimPhase("verifying");
    timerRef.current.push(
      window.setTimeout(() => {
        setSimPhase("verified");
      }, 650)
    );
  };

  useEffect(() => {
    if (prefersReduced) {
      setSimPhase("awaiting_approval");
      return clearTimers;
    }
    const id = window.setTimeout(runSimulation, 380);
    return () => {
      window.clearTimeout(id);
      clearTimers();
    };
  }, [prefersReduced]);

  const statusBadge = (() => {
    switch (simPhase) {
      case "routing":
        return <Badge variant="cobalt">ROUTING INTENT</Badge>;
      case "awaiting_approval":
        return <Badge variant="amber">APPROVAL GATE</Badge>;
      case "verifying":
        return <Badge variant="cobalt">VERIFYING DB DIFF</Badge>;
      case "verified":
        return <Badge variant="emerald">VERIFIED GRAPH</Badge>;
      default:
        return <Badge>STANDBY</Badge>;
    }
  })();

  const isGateWaiting = simPhase === "awaiting_approval";
  const isGateDone = simPhase === "verifying" || simPhase === "verified";
  const isVerified = simPhase === "verified";

  return (
    <>
      <motion.div
        aria-hidden="true"
        style={{ scaleX: scrollScale }}
        className="fixed left-0 top-0 z-50 h-[2.5px] w-full origin-left bg-[#2563EB]"
      />

      <SiteHeader
        currentUser={currentUser}
        showLandingLinks
        runState={simPhase === "routing" || simPhase === "verifying" ? "running" : "idle"}
      />

      <main className="mx-auto flex w-full max-w-[1260px] flex-1 flex-col gap-16 px-6 py-10 pb-20">
        {/* HERO STAGE */}
        <section className="grid items-center gap-10 lg:grid-cols-[1.06fr_0.94fr]">
          <div>
            <h1 className="mb-5 font-[family-name:var(--font-display)] text-[clamp(2.55rem,5vw,4.15rem)] font-bold leading-[0.99] tracking-[-0.04em] text-[#0B0F19]">
              {HERO_WORDS.map((word, idx) => (
                <span
                  key={`${word.text}-${idx}`}
                  className="mr-[0.22em] inline-block overflow-hidden align-bottom pb-1 -mb-1"
                >
                  <motion.span
                    className={cn("inline-block", word.accent && "text-[#2563EB]")}
                    initial={
                      prefersReduced
                        ? false
                        : {
                            y: "108%",
                            opacity: 0.05,
                            clipPath: "inset(0 0 100% 0)",
                          }
                    }
                    animate={{
                      y: "0%",
                      opacity: 1,
                      clipPath: "inset(0 0 0% 0)",
                    }}
                    transition={{
                      delay: prefersReduced ? 0 : idx * 0.055,
                      ...HERO_SPRING,
                    }}
                  >
                    {word.text}
                  </motion.span>
                </span>
              ))}
            </h1>

            <p className="mb-7 max-w-[56ch] text-[15.5px] leading-relaxed text-[#273043]">
              WebIntentOS inside BrowserFlow Studio replaces brittle menu-clicking with
              goal-driven application orchestration: compute shortest-path Action Graphs,
              validate role scopes, pause at consequential approval gates, verify live SQLite
              diffs, and record tamper-evident audit chains.
            </p>

            <div className="flex flex-wrap items-center gap-3.5">
              <motion.div
                style={prefersReduced ? undefined : { x: sMagX, y: sMagY }}
                className="inline-block"
              >
                <Link
                  ref={magRef}
                  href={studioHref}
                  onPointerMove={(e) => {
                    if (prefersReduced || !magRef.current) return;
                    const r = magRef.current.getBoundingClientRect();
                    magX.set((e.clientX - (r.left + r.width / 2)) * 0.22);
                    magY.set((e.clientY - (r.top + r.height / 2)) * 0.26);
                  }}
                  onPointerLeave={() => {
                    magX.set(0);
                    magY.set(0);
                  }}
                  className="btn-magnetic-beam group inline-flex h-11 items-center gap-2.5 rounded-xl border border-[#0B0F19] bg-[#0B0F19] px-5 text-[14px] font-bold text-white shadow-[0_2px_4px_rgba(11,15,25,0.16),0_12px_26px_-8px_rgba(11,15,25,0.3),inset_0_1px_0_rgba(255,255,255,0.18)] transition-colors hover:border-[#2563EB] hover:bg-[#2563EB]"
                >
                  <span>Launch Studio</span>
                  <ArrowRight className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-1" />
                </Link>
              </motion.div>

              <Link
                href="/demo"
                className="inline-flex h-11 items-center rounded-xl border border-slate-900/15 bg-white px-4 text-[13.5px] font-semibold text-[#0B0F19] shadow-xs transition-colors hover:border-[#2563EB]/40 hover:bg-[#F9FAFB]"
              >
                See live app state
              </Link>

              {!currentUser && (
                <Link
                  href="/login?next=/studio"
                  className="px-2 py-1 text-[13.5px] font-semibold text-[#273043] hover:text-[#2563EB]"
                >
                  Sign in
                </Link>
              )}
            </div>

            <div className="mt-7 flex flex-wrap items-center gap-5 border-t border-slate-900/10 pt-5">
              <div className="flex items-baseline gap-2">
                <strong className="font-[family-name:var(--font-display)] text-3xl font-bold tracking-[-0.04em] text-[#2563EB] tabular-nums">
                  {initialActionsCount}
                </strong>
                <span className="font-mono text-xs font-medium text-[#273043]">
                  executable app actions
                </span>
              </div>
              <span className="h-1 w-1 rounded-full bg-slate-400" aria-hidden="true" />
              <div className="flex items-baseline gap-2">
                <strong className="font-[family-name:var(--font-display)] text-3xl font-bold tracking-[-0.04em] text-[#0B0F19] tabular-nums">
                  {initialRunsCount}
                </strong>
                <span className="font-mono text-xs font-medium text-[#273043]">
                  audited runs stored
                </span>
              </div>
            </div>
          </div>

          {/* INTERACTIVE PLAYABLE WORKFLOW FLOWCHART SANDBOX */}
          <div
            onPointerMove={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              setCoords({
                x: Math.max(0, Math.round(e.clientX - r.left)),
                y: Math.max(0, Math.round(e.clientY - r.top)),
              });
            }}
            className="overflow-hidden rounded-2xl border border-slate-900/15 bg-white shadow-[0_18px_40px_-14px_rgba(11,15,25,0.16),inset_0_1px_0_rgba(255,255,255,0.95)]"
            aria-label="Interactive Workflow Flowchart Simulator"
          >
            {/* Dark Obsidian Hardware Instrument Header */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-900/20 bg-[#0B0F19] px-4 py-2.5 text-white">
              <div className="flex items-center gap-3">
                <span className="font-mono text-xs font-semibold tracking-tight text-white">
                  workflow_graph // live_preview
                </span>
                <span className="hidden font-mono text-[10px] text-slate-400 sm:inline">
                  [X:{String(coords.x).padStart(3, "0")} Y:{String(coords.y).padStart(3, "0")}]
                </span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={runSimulation}
                  className="inline-flex items-center gap-1.5 rounded-full border border-white/25 bg-white/10 px-2.5 py-1 font-mono text-[11px] font-semibold text-white transition-colors hover:bg-white/20 cursor-pointer"
                >
                  <Play className="h-3 w-3" />
                  Replay Execution
                </button>
                {statusBadge}
              </div>
            </div>

            <div className="relative flex flex-col gap-5 bg-[#F9FAFB] p-4">
              {/* SVG Bezier Wires */}
              <svg
                className="pointer-events-none absolute inset-0 h-full w-full"
                viewBox="0 0 600 380"
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                <path d="M 300 66 C 300 78, 300 80, 300 92" fill="none" stroke="rgba(15,23,42,0.14)" strokeWidth="2" />
                <path d="M 300 160 C 260 176, 165 174, 145 196" fill="none" stroke="rgba(15,23,42,0.14)" strokeWidth="2" />
                <path d="M 300 160 C 340 176, 435 174, 455 196" fill="none" stroke="rgba(15,23,42,0.14)" strokeWidth="2" />
                <path d="M 145 290 C 165 306, 260 304, 300 316" fill="none" stroke="rgba(15,23,42,0.14)" strokeWidth="2" />
                <path d="M 455 290 C 435 306, 340 304, 300 316" fill="none" stroke="rgba(15,23,42,0.14)" strokeWidth="2" />

                {/* Active Animated Wires */}
                <motion.path
                  d="M 300 66 C 300 78, 300 80, 300 92"
                  fill="none"
                  stroke="#2563EB"
                  strokeWidth="2.5"
                  initial={{ pathLength: 0 }}
                  animate={{ pathLength: simPhase !== "idle" ? 1 : 0 }}
                  transition={{ duration: 0.4 }}
                />
                <motion.path
                  d="M 300 160 C 260 176, 165 174, 145 196"
                  fill="none"
                  stroke="#2563EB"
                  strokeWidth="2.5"
                  initial={{ pathLength: 0 }}
                  animate={{ pathLength: isGateWaiting || isGateDone ? 1 : 0 }}
                  transition={{ duration: 0.45 }}
                />
                <motion.path
                  d="M 300 160 C 340 176, 435 174, 455 196"
                  fill="none"
                  stroke={isGateDone ? "#10B981" : "#F59E0B"}
                  strokeWidth="2.5"
                  initial={{ pathLength: 0 }}
                  animate={{ pathLength: isGateWaiting || isGateDone ? 1 : 0 }}
                  transition={{ duration: 0.5 }}
                />
                <motion.path
                  d="M 145 290 C 165 306, 260 304, 300 316"
                  fill="none"
                  stroke="#10B981"
                  strokeWidth="2.5"
                  initial={{ pathLength: 0 }}
                  animate={{ pathLength: isGateDone ? 1 : 0 }}
                  transition={{ duration: 0.45 }}
                />
                <motion.path
                  d="M 455 290 C 435 306, 340 304, 300 316"
                  fill="none"
                  stroke="#10B981"
                  strokeWidth="2.5"
                  initial={{ pathLength: 0 }}
                  animate={{ pathLength: isGateDone ? 1 : 0 }}
                  transition={{ duration: 0.45 }}
                />
              </svg>

              {/* Node 1: Intent */}
              <motion.div
                animate={{ scale: simPhase === "routing" ? [0.99, 1.01, 1] : 1 }}
                transition={SNAPPY}
                className={cn(
                  "relative z-10 rounded-xl border px-3.5 py-2.5 transition-colors",
                  simPhase !== "idle"
                    ? "border-[#2563EB] bg-[#EFF6FF]"
                    : "border-slate-900/15 bg-white"
                )}
              >
                <div className="mb-1 flex items-center justify-between text-[11px]">
                  <span className="font-mono font-bold uppercase tracking-wider text-[#2563EB]">
                    1 · User Intent
                  </span>
                  <span className="font-mono text-[#4E596E]">0ms</span>
                </div>
                <div className="text-[13px] font-bold text-[#0B0F19]">
                  &ldquo;Find why payment PAY-1002 failed &amp; issue refund&rdquo;
                </div>
              </motion.div>

              {/* Node 2: Planner + Policy */}
              <motion.div
                animate={{ scale: simPhase === "routing" ? [0.99, 1.01, 1] : 1 }}
                transition={SNAPPY}
                className={cn(
                  "relative z-10 rounded-xl border px-3.5 py-2.5 transition-colors",
                  simPhase !== "idle"
                    ? "border-[#2563EB] bg-[#EFF6FF]"
                    : "border-slate-900/15 bg-white"
                )}
              >
                <div className="mb-1 flex items-center justify-between text-[11px]">
                  <span className="font-mono font-bold uppercase tracking-wider text-[#1D4ED8]">
                    2 · Intent Planner + Policy
                  </span>
                  <span className="font-mono text-[#4E596E]">Dijkstra Cost 1.0</span>
                </div>
                <div className="text-[13px] font-bold text-[#0B0F19]">
                  Shortest Action Path + Role Scope Check
                </div>
              </motion.div>

              {/* Branch Row: Step 1 & Approval Gate */}
              <div className="relative z-10 grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div
                  className={cn(
                    "rounded-xl border px-3.5 py-2.5 transition-colors",
                    isGateWaiting || isGateDone
                      ? "border-[#10B981]/50 bg-[#ECFDF5]"
                      : "border-slate-900/15 bg-white"
                  )}
                >
                  <div className="mb-1 flex items-center justify-between gap-2">
                    <Badge variant="emerald">STEP 1</Badge>
                    <span className="font-mono text-[10px] text-[#4E596E]">app_action</span>
                  </div>
                  <div className="text-[13px] font-bold text-[#0B0F19]">
                    Inspect PAY-1002
                  </div>
                  <div className="font-mono text-[11px] text-[#4E596E]">
                    error_code = insufficient_funds
                  </div>
                </div>

                <div
                  className={cn(
                    "rounded-xl border px-3.5 py-2.5 transition-colors",
                    isGateWaiting
                      ? "border-[#F59E0B] bg-[#FFFBEB] outline-2 outline-[#F59E0B]/30"
                      : isGateDone
                        ? "border-[#10B981]/50 bg-[#ECFDF5]"
                        : "border-slate-900/15 bg-white"
                  )}
                >
                  <div className="mb-1 flex items-center justify-between gap-2">
                    {isGateDone ? (
                      <Badge variant="emerald">APPROVED</Badge>
                    ) : (
                      <Badge variant="amber">
                        <ShieldAlert className="h-3 w-3" />
                        Awaiting Sign-Off
                      </Badge>
                    )}
                    <span className="font-mono text-[10px] text-[#4E596E]">mutation</span>
                  </div>
                  <div className="text-[13px] font-bold text-[#0B0F19]">Approval Gate</div>
                  <div className="text-[11px] text-[#4E596E]">
                    {isGateDone
                      ? "PAY-1002 committed via idempotency"
                      : "Refund $1,290 -> failed to refunded"}
                  </div>
                  {!isGateDone && (
                    <div className="mt-2">
                      <button
                        type="button"
                        onClick={approveMutation}
                        className="inline-flex items-center gap-1.5 rounded-md border border-[#F59E0B] bg-[#0B0F19] px-2.5 py-1 text-[11px] font-bold text-white transition-colors hover:border-[#2563EB] hover:bg-[#2563EB] cursor-pointer"
                      >
                        Approve Mutation
                      </button>
                    </div>
                  )}
                </div>
              </div>

              {/* Node 5: Verified */}
              <div
                className={cn(
                  "relative z-10 rounded-xl border px-3.5 py-2.5 transition-colors",
                  isVerified
                    ? "border-[#10B981]/60 bg-[#ECFDF5]"
                    : "border-slate-900/15 bg-white"
                )}
              >
                <div className="mb-1 flex items-center justify-between gap-2">
                  <Badge variant={isVerified ? "emerald" : "default"}>
                    <CheckCircle2 className="h-3 w-3" />
                    STATE &amp; EVIDENCE VERIFIED
                  </Badge>
                  <span className="font-mono text-[10px] text-[#4E596E]">SHA-256 Chain</span>
                </div>
                <div className="text-[13px] font-bold text-[#0B0F19]">
                  Postcondition Passed · Ledger Immutable
                </div>
                <code className="mt-1.5 inline-block rounded border border-slate-900/10 bg-slate-900/5 px-2 py-0.5 font-mono text-[10.5px] text-[#273043]">
                  {isVerified
                    ? "sha256:9f4a81d0...c2e1 · PAY-1002: failed -> refunded"
                    : "Pending verification"}
                </code>
              </div>
            </div>
          </div>
        </section>

        {/* BENTO CAPABILITY GRID */}
        <section id="workflow-engine" className="flex flex-col gap-5">
          <div>
            <h2 className="font-[family-name:var(--font-display)] text-2xl font-bold tracking-[-0.03em] text-[#0B0F19]">
              Built for transparent goal execution
            </h2>
            <p className="mt-1 text-sm text-[#4E596E]">
              Every step from natural language prompt to verified result is inspectable, editable,
              and gated by explicit policy rules.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <BentoCard
              index="01"
              wide
              title="Interactive Flowchart + Editable Step Specs"
              description="Every proposed workflow renders immediately as an interconnected flowchart alongside detailed step goals. Switch between flowchart topology, visual step forms, or raw JSON before approving execution."
            />
            <BentoCard
              index="02"
              title="Smart Intent & Site Clarification"
              description="Detects missing parameters, ambiguous multi-payment entities, or unspecified web domains and presents one-click disambiguation options inline."
            />
            <BentoCard
              index="03"
              title="Hold-to-Approve Mutation Gates"
              description="Consequential operations pause for explicit operator sign-off with before-and-after diff previews and tactile hold confirmation."
            />
            <BentoCard
              index="04"
              wide
              title="Per-User Data Isolation & Tamper-Evident Audit"
              description="Isolates every operator workspace across 7 SQLite business tables, checks role scopes on every action, verifies real DB diffs, and writes secret-redacted SHA-256 hash chains."
            />
          </div>
        </section>

        {/* OBSIDIAN CLOSING MONOLITH CTA */}
        <section
          id="architecture"
          className="flex flex-wrap items-center justify-between gap-6 rounded-2xl border border-[#0B0F19] bg-[#0B0F19] px-7 py-7 text-white shadow-[0_20px_44px_-16px_rgba(11,15,25,0.35)]"
        >
          <div>
            <h2 className="font-[family-name:var(--font-display)] text-2xl font-bold tracking-[-0.025em] text-white">
              Ready to orchestrate real workflows?
            </h2>
            <p className="mt-1 text-sm text-slate-300">
              Launch the Spatial Intent Studio or inspect the live SQLite Business App State store.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Link
              href={studioHref}
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2563EB] px-4.5 text-[13.5px] font-bold text-white transition-colors hover:bg-[#1D4ED8]"
            >
              Launch Studio
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/demo"
              className="inline-flex h-10 items-center rounded-xl border border-white/25 bg-white/10 px-4 text-[13.5px] font-semibold text-white transition-colors hover:bg-white/20"
            >
              See live app state
            </Link>
          </div>
        </section>
      </main>
    </>
  );
}
