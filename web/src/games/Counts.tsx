import { cn } from "@/lib/utils";
import type { Game } from "@/lib/endpoints";
import { countParts } from "./describe";

export const shapes = {
  inaccuracy: "rounded-full",
  mistake: "rounded-full bg-current",
  blunder: "rotate-45 scale-90 rounded-[1px] bg-current",
} as const;

export function Counts({
  counts,
  className,
}: {
  counts: NonNullable<Game["counts"]>;
  className?: string;
}) {
  return (
    <p className={cn("flex flex-wrap gap-x-3 gap-y-1", className)}>
      {countParts(counts).map(({ severity, text }, index) => (
        <span key={severity} className="inline-flex items-center gap-1.5">
          {index > 0 && <span className="sr-only">, </span>}
          <span
            aria-hidden="true"
            className={cn(
              "size-2.5 shrink-0 border-2 border-current text-destructive",
              shapes[severity],
            )}
          />
          <span className="font-semibold">{text}</span>
        </span>
      ))}
    </p>
  );
}
