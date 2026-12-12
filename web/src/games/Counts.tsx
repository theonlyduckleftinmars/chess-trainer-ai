import { SeverityMark } from "@/components/SeverityMark";
import { cn } from "@/lib/utils";
import type { Game } from "@/lib/endpoints";
import { countParts } from "./describe";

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
        <span key={severity} className="inline-flex items-center">
          {index > 0 && <span className="sr-only">, </span>}
          <SeverityMark severity={severity} word={text} />
        </span>
      ))}
    </p>
  );
}
