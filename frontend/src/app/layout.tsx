import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppProviders } from "@/components/providers";
import { SpatialBackdrop } from "@/components/spatial-backdrop";
import "./globals.css";

export const metadata: Metadata = {
  title: "BrowserFlow Studio — Spatial Intent OS",
  description:
    "Goal-driven web and internal application orchestration with flowchart inspection, human approval gates, state verification, and tamper-evident audit trails.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#F4F5F7] text-[#0B0F19] antialiased selection:bg-[#2563EB]/20">
        <SpatialBackdrop />
        <div className="relative z-10 min-h-screen flex flex-col">
          <AppProviders>{children}</AppProviders>
        </div>
      </body>
    </html>
  );
}
