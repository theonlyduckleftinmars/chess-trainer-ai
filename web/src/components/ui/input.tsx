import * as React from "react";
import { cn, focusRing } from "@/lib/utils";

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(
        "h-11 w-full min-w-0 rounded-sm border border-line-strong bg-paper px-3 text-base text-ink transition-colors selection:bg-cobalt selection:text-on-cobalt placeholder:text-muted disabled:cursor-not-allowed disabled:opacity-45",
        focusRing,
        "aria-invalid:border-error-ink aria-invalid:shadow-[inset_0_0_0_1px_var(--error-ink)]",
        className,
      )}
      {...props}
    />
  );
}

export { Input };
