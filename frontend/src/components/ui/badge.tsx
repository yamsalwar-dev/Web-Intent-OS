import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-semibold tracking-tight transition-colors",
  {
    variants: {
      variant: {
        default: "border-slate-900/12 bg-[#F9FAFB] text-[#273043]",
        cobalt: "border-[#2563EB]/25 bg-[#EFF6FF] text-[#1D4ED8]",
        emerald: "border-[#10B981]/35 bg-[#ECFDF5] text-[#065F46]",
        amber: "border-[#F59E0B]/45 bg-[#FFFBEB] text-[#92400E]",
        destructive: "border-[#B91C1C]/30 bg-[#FEF2F2] text-[#7F1D1D]",
        obsidian: "border-[#0B0F19] bg-[#0B0F19] text-white",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
