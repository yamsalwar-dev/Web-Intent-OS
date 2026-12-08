"use client";

import { useEffect, useRef } from "react";

export function SpatialBackdrop() {
  const gridRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (
      typeof window === "undefined" ||
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
    ) {
      return;
    }
    let tx = 0;
    let ty = 0;
    let raf: number | null = null;
    const commit = () => {
      raf = null;
      if (gridRef.current) {
        gridRef.current.style.transform = `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, 0)`;
      }
    };
    const onMove = (e: PointerEvent) => {
      tx = (e.clientX / Math.max(window.innerWidth, 1) - 0.5) * -14;
      ty = (e.clientY / Math.max(window.innerHeight, 1) - 0.5) * -14;
      if (!raf) raf = requestAnimationFrame(commit);
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onMove);
      if (raf) cancelAnimationFrame(raf);
    };
  }, []);

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[radial-gradient(ellipse_75%_55%_at_50%_-10%,rgba(37,99,235,0.06),transparent_65%),#F4F5F7]"
    >
      <div
        ref={gridRef}
        className="spatial-dot-grid absolute -inset-12 will-change-transform"
      />
      <div className="spatial-noise absolute inset-0 opacity-[0.03] mix-blend-multiply" />
    </div>
  );
}
