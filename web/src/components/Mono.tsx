import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

export const mono = "font-mono tracking-[-0.01em] tabular-nums";

export function Mono({ className, ...props }: ComponentProps<"span">) {
  return <span className={cn(mono, className)} {...props} />;
}
