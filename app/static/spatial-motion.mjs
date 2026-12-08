import { animate, inView, stagger } from "/static/vendor/motion.mjs";

const SNAPPY = { type: "spring", stiffness: 300, damping: 25 };
const FLUID = { type: "spring", stiffness: 120, damping: 18 };
const HERO_SPRING = { type: "spring", stiffness: 140, damping: 18 };

function isReducedMotion() {
  return Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
}

/* -------------------------------------------------------------------------
 * 1. Architectural Drafting Grid Cursor Parallax (GPU transform3d)
 * ---------------------------------------------------------------------- */
function initSpatialGridParallax() {
  const dotGrid = document.querySelector(".spatial-dot-grid");
  if (!dotGrid || isReducedMotion()) return;
  let targetX = 0;
  let targetY = 0;
  let rafId = null;

  const commit = () => {
    rafId = null;
    dotGrid.style.transform = `translate3d(${targetX.toFixed(2)}px, ${targetY.toFixed(2)}px, 0)`;
  };

  window.addEventListener(
    "pointermove",
    (e) => {
      const nx = (e.clientX / Math.max(window.innerWidth, 1) - 0.5) * -14;
      const ny = (e.clientY / Math.max(window.innerHeight, 1) - 0.5) * -14;
      targetX = nx;
      targetY = ny;
      if (!rafId) rafId = requestAnimationFrame(commit);
    },
    { passive: true }
  );
}

/* -------------------------------------------------------------------------
 * 2. Magnetic CTA & Landing Hero Masked Word Reveal
 * ---------------------------------------------------------------------- */
function initLandingChoreography() {
  const heroTitle = document.querySelector(".hero-title");
  if (!heroTitle) return;

  const words = heroTitle.querySelectorAll(".hero-word");
  if (words.length) {
    if (isReducedMotion()) {
      words.forEach((w) => {
        w.style.opacity = "1";
        w.style.transform = "none";
        w.style.clipPath = "none";
      });
    } else {
      animate(
        words,
        {
          y: ["105%", "0%"],
          opacity: [0.05, 1],
          clipPath: ["inset(0 0 100% 0)", "inset(0 0 0% 0)"],
        },
        {
          delay: stagger(0.06),
          ...HERO_SPRING,
        }
      );
    }
  }

  // Magnetic pull on primary CTA
  document.querySelectorAll(".btn-magnetic").forEach((btn) => {
    if (isReducedMotion()) return;
    btn.addEventListener("pointermove", (e) => {
      const rect = btn.getBoundingClientRect();
      const dx = (e.clientX - (rect.left + rect.width / 2)) * 0.2;
      const dy = (e.clientY - (rect.top + rect.height / 2)) * 0.25;
      animate(btn, { x: dx, y: dy }, { type: "spring", stiffness: 320, damping: 22 });
    });
    btn.addEventListener("pointerleave", () => {
      animate(btn, { x: 0, y: 0 }, SNAPPY);
    });
  });

  // 3D Perspective Tilt + Radial Spotlight on Bento cards (capped ±3deg)
  document.querySelectorAll(".cap-panel").forEach((panel) => {
    if (!panel.dataset.spatialBound) {
      panel.dataset.spatialBound = "1";
      panel.addEventListener("pointermove", (e) => {
        const r = panel.getBoundingClientRect();
        const px = e.clientX - r.left;
        const py = e.clientY - r.top;
        panel.style.setProperty("--spot-x", `${px}px`);
        panel.style.setProperty("--spot-y", `${py}px`);
        if (isReducedMotion()) return;
        const ry = ((px / Math.max(r.width, 1)) - 0.5) * 6; // ±3 deg
        const rx = ((py / Math.max(r.height, 1)) - 0.5) * -6; // ±3 deg
        animate(
          panel,
          { transform: `perspective(900px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)` },
          { duration: 0.14, easing: "ease-out" }
        );
      });
      panel.addEventListener("pointerleave", () => {
        if (!isReducedMotion()) {
          animate(panel, { transform: "perspective(900px) rotateX(0deg) rotateY(0deg)" }, SNAPPY);
        }
      });
    }
  });

  if (!isReducedMotion()) {
    const panels = document.querySelectorAll(".cap-panel");
    if (panels.length) {
      inView("#workflow-engine", () => {
        animate(panels, { y: [18, 0], opacity: [0.35, 1] }, { delay: stagger(0.06), ...FLUID });
      });
    }
  }
}

/* -------------------------------------------------------------------------
 * 3. Playable Hero Workflow Simulation Sandbox
 * ---------------------------------------------------------------------- */
function initHeroSandbox() {
  const sandbox = document.getElementById("hero-sandbox");
  if (!sandbox) return;

  const statusPill = document.getElementById("hero-sim-status");
  const replayBtn = document.getElementById("hero-replay-btn");
  const approveBtn = document.getElementById("hero-approve-btn");
  const nIntent = document.getElementById("sim-node-intent");
  const nPlanner = document.getElementById("sim-node-planner");
  const nStep1 = document.getElementById("sim-node-step1");
  const nGate = document.getElementById("sim-node-gate");
  const nVerified = document.getElementById("sim-node-verified");
  const gateBadge = document.getElementById("sim-gate-badge");
  const gateHint = document.getElementById("sim-gate-hint");
  const verifiedHash = document.getElementById("sim-verified-hash");

  const p1 = document.getElementById("sim-path-1");
  const p2L = document.getElementById("sim-path-2l");
  const p2R = document.getElementById("sim-path-2r");
  const p3L = document.getElementById("sim-path-3l");
  const p3R = document.getElementById("sim-path-3r");

  const pkt1 = document.getElementById("sim-pkt-1");
  const pkt2L = document.getElementById("sim-pkt-2l");
  const pkt2R = document.getElementById("sim-pkt-2r");
  const pkt3L = document.getElementById("sim-pkt-3l");
  const pkt3R = document.getElementById("sim-pkt-3r");

  let simState = "idle";
  let timers = [];

  function clearTimers() {
    timers.forEach((t) => clearTimeout(t));
    timers = [];
  }

  function travelPacket(pathEl, pktEl, durationMs, colorHex) {
    if (!pathEl || !pktEl) return;
    if (colorHex) pktEl.setAttribute("fill", colorHex);
    const total = pathEl.getTotalLength();
    pathEl.style.strokeDasharray = `${total}`;
    pathEl.style.strokeDashoffset = `${total}`;
    if (isReducedMotion()) {
      pathEl.style.strokeDashoffset = "0";
      pktEl.style.opacity = "0";
      return;
    }
    pktEl.style.opacity = "1";
    const start = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - start) / durationMs);
      const eased = 1 - Math.pow(1 - t, 3);
      pathEl.style.strokeDashoffset = String(total * (1 - eased));
      const pt = pathEl.getPointAtLength(total * eased);
      pktEl.setAttribute("cx", pt.x.toFixed(1));
      pktEl.setAttribute("cy", pt.y.toFixed(1));
      if (t < 1) {
        requestAnimationFrame(step);
      } else {
        pktEl.style.opacity = "0";
      }
    };
    requestAnimationFrame(step);
  }

  function setNodeActive(el, cls, active) {
    if (!el) return;
    el.classList.toggle(cls, active);
    if (active && !isReducedMotion()) {
      animate(el, { scale: [0.985, 1.015, 1] }, SNAPPY);
    }
  }

  function resetAll() {
    clearTimers();
    [nIntent, nPlanner, nStep1, nGate, nVerified].forEach((n) => {
      if (n) n.classList.remove("is-active", "is-gate-waiting", "is-verified");
    });
    [p1, p2L, p2R, p3L, p3R].forEach((p) => {
      if (p) {
        p.style.strokeDasharray = "none";
        p.style.strokeDashoffset = "0";
        p.classList.remove("is-active", "is-verified", "is-amber");
      }
    });
    [pkt1, pkt2L, pkt2R, pkt3L, pkt3R].forEach((c) => {
      if (c) c.style.opacity = "0";
    });
    if (gateBadge) {
      gateBadge.className = "approval-tag";
      gateBadge.textContent = "Awaiting Sign-Off";
    }
    if (gateHint) gateHint.textContent = "Refund $1,290 -> failed to refunded";
    if (approveBtn) {
      approveBtn.classList.remove("hidden");
      approveBtn.disabled = false;
      approveBtn.textContent = "Approve Mutation";
    }
    if (verifiedHash) verifiedHash.textContent = "Pending verification";
  }

  function runSimulation() {
    resetAll();
    simState = "running";
    if (statusPill) {
      statusPill.className = "badge badge-running";
      statusPill.textContent = "ROUTING INTENT";
    }
    setNodeActive(nIntent, "is-active", true);

    timers.push(
      setTimeout(() => {
        if (p1) p1.classList.add("is-active");
        travelPacket(p1, pkt1, 420, "#2563EB");
      }, 150)
    );

    timers.push(
      setTimeout(() => {
        setNodeActive(nPlanner, "is-active", true);
        if (p2L) p2L.classList.add("is-active");
        if (p2R) p2R.classList.add("is-amber");
        travelPacket(p2L, pkt2L, 480, "#2563EB");
        travelPacket(p2R, pkt2R, 520, "#F59E0B");
      }, 620)
    );

    timers.push(
      setTimeout(() => {
        setNodeActive(nStep1, "is-verified", true);
        setNodeActive(nGate, "is-gate-waiting", true);
        simState = "awaiting_approval";
        if (statusPill) {
          statusPill.className = "badge badge-awaiting_approval";
          statusPill.textContent = "APPROVAL GATE";
        }
        if (approveBtn && !isReducedMotion()) {
          animate(approveBtn, { scale: [0.95, 1.04, 1] }, SNAPPY);
        }
      }, 1180)
    );
  }

  function approveGate() {
    if (simState !== "awaiting_approval" && simState !== "idle") return;
    simState = "approved";
    if (nGate) {
      nGate.classList.remove("is-gate-waiting");
      nGate.classList.add("is-verified");
    }
    if (gateBadge) {
      gateBadge.className = "badge badge-succeeded";
      gateBadge.textContent = "APPROVED";
    }
    if (gateHint) gateHint.textContent = "PAY-1002 committed via idempotency";
    if (approveBtn) {
      if (!isReducedMotion()) {
        animate(approveBtn, { scale: [1, 0.92, 1.04, 1] }, SNAPPY);
      }
      approveBtn.classList.add("hidden");
    }
    if (statusPill) {
      statusPill.className = "badge badge-running";
      statusPill.textContent = "VERIFYING DB DIFF";
    }
    if (p3L) p3L.classList.add("is-verified");
    if (p3R) p3R.classList.add("is-verified");
    travelPacket(p3L, pkt3L, 460, "#10B981");
    travelPacket(p3R, pkt3R, 460, "#10B981");

    timers.push(
      setTimeout(() => {
        setNodeActive(nVerified, "is-verified", true);
        if (verifiedHash) verifiedHash.textContent = "sha256:9f4a81d0...c2e1 · PAY-1002: failed -> refunded";
        if (statusPill) {
          statusPill.className = "badge badge-succeeded";
          statusPill.textContent = "VERIFIED GRAPH";
        }
        simState = "verified";
      }, 500)
    );
  }

  if (replayBtn) {
    replayBtn.addEventListener("click", () => runSimulation());
  }
  if (approveBtn) {
    approveBtn.addEventListener("click", () => approveGate());
  }

  // Start paused neatly on the Approval Gate so visitors immediately experience interactive sign-off
  if (isReducedMotion()) {
    setNodeActive(nIntent, "is-active", true);
    setNodeActive(nPlanner, "is-active", true);
    setNodeActive(nStep1, "is-verified", true);
    setNodeActive(nGate, "is-gate-waiting", true);
    simState = "awaiting_approval";
    if (statusPill) {
      statusPill.className = "badge badge-awaiting_approval";
      statusPill.textContent = "APPROVAL GATE";
    }
  } else {
    timers.push(setTimeout(runSimulation, 420));
  }
}

/* -------------------------------------------------------------------------
 * 4. Studio Exported Motion Primitives (consumed cleanly by app.js)
 * ---------------------------------------------------------------------- */
function morphPromptToComposer(sourceEl, targetInput, text) {
  if (!sourceEl || !targetInput || isReducedMotion()) return;
  const sRect = sourceEl.getBoundingClientRect();
  const tRect = targetInput.getBoundingClientRect();
  if (!sRect.width || !tRect.width) return;

  const ghost = document.createElement("div");
  ghost.className = "prompt-morph-ghost";
  ghost.textContent = String(text || "").slice(0, 72) + (String(text || "").length > 72 ? "..." : "");
  ghost.style.left = `${sRect.left}px`;
  ghost.style.top = `${sRect.top}px`;
  ghost.style.width = `${Math.min(sRect.width, 320)}px`;
  document.body.appendChild(ghost);

  const dx = tRect.left + 12 - sRect.left;
  const dy = tRect.top + 8 - sRect.top;
  const anim = animate(
    ghost,
    {
      x: [0, dx],
      y: [0, dy],
      scale: [1, 0.94],
      opacity: [0.95, 0.2],
    },
    { duration: 0.42, easing: [0.16, 1, 0.3, 1] }
  );
  anim.finished
    .catch(() => {})
    .finally(() => {
      ghost.remove();
      animate(targetInput, { scale: [1, 1.01, 1] }, SNAPPY);
    });
}

function animateTabPill(inkBar, activeBtn) {
  if (!inkBar || !activeBtn) return;
  if (isReducedMotion()) {
    inkBar.style.width = `${activeBtn.offsetWidth}px`;
    inkBar.style.transform = `translateX(${activeBtn.offsetLeft}px)`;
    return;
  }
  animate(
    inkBar,
    {
      x: activeBtn.offsetLeft,
      width: activeBtn.offsetWidth,
    },
    SNAPPY
  );
}

function cascadeWorkflowNodes(container) {
  if (!container || isReducedMotion()) return;
  const nodes = container.querySelectorAll(".fc-node");
  if (nodes.length) {
    animate(nodes, { y: [12, 0], opacity: [0.05, 1] }, { delay: stagger(0.05), ...SNAPPY });
  }
  container.querySelectorAll(".fc-edge-line").forEach((line, idx) => {
    const len = typeof line.getTotalLength === "function" ? line.getTotalLength() : 28;
    line.style.strokeDasharray = `${len}`;
    line.style.strokeDashoffset = `${len}`;
    animate(line, { strokeDashoffset: [len, 0] }, { duration: 0.28, delay: 0.05 * idx, easing: "ease-out" });
  });
}

function bounceBadge(el) {
  if (!el || isReducedMotion()) return;
  animate(el, { scale: [1, 1.32, 0.94, 1] }, SNAPPY);
}

function attachHoldToApprove(btn, options = {}) {
  if (!btn || btn.dataset.holdBound === "1") return;
  btn.dataset.holdBound = "1";
  const durationMs = options.durationMs || 800;
  let holdStart = 0;
  let rafId = null;
  let triggered = false;

  function setProgress(pct) {
    btn.style.setProperty("--hold-pct", `${Math.min(100, Math.max(0, pct))}%`);
    const ring = btn.querySelector(".hold-ring-progress");
    if (ring) {
      const circ = 44; // r=7 -> ~43.98
      ring.style.strokeDashoffset = String(circ * (1 - Math.min(1, Math.max(0, pct / 100))));
    }
  }

  function cancelHold() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    holdStart = 0;
    btn.classList.remove("is-holding");
    if (!triggered) setProgress(0);
  }

  function completeHold() {
    triggered = true;
    btn.classList.remove("is-holding");
    setProgress(100);
    const dock = btn.closest(".approval-dock");
    if (dock && !isReducedMotion()) {
      animate(dock, { x: [0, -4, 4, -2, 2, 0] }, { duration: 0.24 });
    }
    if (typeof options.onComplete === "function") {
      options.onComplete();
    }
    setTimeout(() => {
      triggered = false;
      setProgress(0);
    }, 350);
  }

  function startHold(e) {
    if (btn.disabled) return;
    if (btn.dataset.requiresHold !== "true" || isReducedMotion()) {
      completeHold();
      return;
    }
    if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
    if (e.type === "keydown") e.preventDefault();
    if (rafId || holdStart) return;

    triggered = false;
    holdStart = performance.now();
    btn.classList.add("is-holding");

    const tick = (now) => {
      const pct = ((now - holdStart) / durationMs) * 100;
      setProgress(pct);
      if (pct >= 100) {
        rafId = null;
        completeHold();
      } else {
        rafId = requestAnimationFrame(tick);
      }
    };
    rafId = requestAnimationFrame(tick);
  }

  btn.addEventListener("pointerdown", startHold);
  btn.addEventListener("pointerup", cancelHold);
  btn.addEventListener("pointerleave", cancelHold);
  btn.addEventListener("pointercancel", cancelHold);
  btn.addEventListener("keydown", startHold);
  btn.addEventListener("keyup", cancelHold);
  // Keyboard/AT single-click fallback for non-pointer accessibility
  btn.addEventListener("click", (e) => {
    if (e.detail === 0 && !triggered && !btn.disabled) {
      completeHold();
    }
  });
}

window.SpatialMotion = {
  morphPromptToComposer,
  animateTabPill,
  cascadeWorkflowNodes,
  bounceBadge,
  attachHoldToApprove,
};
window.dispatchEvent(new CustomEvent("spatial-motion-ready"));

document.addEventListener("DOMContentLoaded", () => {
  initSpatialGridParallax();
  initLandingChoreography();
  initHeroSandbox();
});
