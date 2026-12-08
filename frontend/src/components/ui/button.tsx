import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-[13px] font-semibold transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB]/40 disabled:pointer-events-none disabled:opacity-50 active:scale-[0.985] cursor-pointer",
  {
    variants: {
      variant: {
        default:
          "bg-[#2563EB] text-white shadow-[0_1px_2px_rgba(11,15,25,0.14),inset_0_1px_0_rgba(255,255,255,0.2)] hover:bg-[#1D4ED8] hover:shadow-[0_6px_16px_rgba(11,15,25,0.18)]",
        obsidian:
          "bg-[#0B0F19] text-white border border-[#0B0F19] shadow-[0_2px_4px_rgba(11,15,25,0.16),0_12px_26px_-8px_rgba(11,15,25,0.32),inset_0_1px_0_rgba(255,255,255,0.18)] hover:bg-[#2563EB] hover:border-[#2563EB]",
        secondary:
          "bg-white text-[#0B0F19] border border-slate-900/15 shadow-[0_1px_2px_rgba(11,15,25,0.04),inset_0_1px_0_rgba(255,255,255,0.9)] hover:border-[#2563EB]/40 hover:bg-[#F9FAFB]",
        outline:
          "border border-slate-900/15 bg-transparent text-[#0B0F19] hover:bg-slate-900/5",
        ghost:
          "text-[#4E596E] hover:bg-slate-900/5 hover:text-[#0B0F19]",
        destructive:
          "bg-[#B91C1C] text-white hover:bg-[#991B1B] shadow-[0_1px_2px_rgba(11,15,25,0.12)]",
        success:
          "bg-[#047857] text-white hover:bg-[#065F46] shadow-[0_1px_2px_rgba(11,15,25,0.12)]",
      },
      size: {
        default: "h-9 px-3.5 py-2",
        sm: "h-8 rounded-md px-2.5 text-xs",
        lg: "h-11 rounded-xl px-5 text-sm",
        icon: "h-8 w-8 p-0",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";

export { buttonVariants };
