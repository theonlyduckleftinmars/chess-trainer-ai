import { m } from "motion/react";
import { cn } from "@/lib/utils";
import { useReducedMotion } from "@/review/useReducedMotion";

const SLIDE = { type: "spring", bounce: 0, duration: 0.42 } as const;
const SNAP = { duration: 0 } as const;

export function CurrentBar({
  group,
  className,
}: {
  group: string;
  className: string;
}) {
  const reduced = useReducedMotion();

  return (
    <m.span
      aria-hidden="true"
      data-current-bar=""
      layoutId={group}
      layoutCrossfade={false}
      transition={reduced ? SNAP : SLIDE}
      className={cn("absolute h-0.5 rounded-sm bg-ink", className)}
    />
  );
}
