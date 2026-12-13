import { useId } from "react";
import { Card } from "@/components/Card";
import { Mono, mono } from "@/components/Mono";
import { sectionTitle } from "@/components/printStyles";
import type { FlaggedMove } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { chartMove } from "./labels";
import { SlidingNumber } from "./SlidingNumber";
import { WinningChances } from "./WinningChances";

export function ChancesCard({
  chances,
  mistakes,
  position,
  onSelect,
}: {
  chances: readonly number[];
  mistakes: readonly FlaggedMove[];
  position: number;
  onSelect: (position: number) => void;
}) {
  const headingId = useId();
  const last = chances.length - 1;

  return (
    <Card as="section" aria-labelledby={headingId} className="min-w-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-5 gap-y-2">
        <h2 id={headingId} className={sectionTitle}>
          Your winning chances
        </h2>
        <p className="inline-flex items-baseline gap-3 text-small text-muted">
          <span>
            Move <Mono>{chartMove(position, last)}</Mono>
          </span>
          <span
            className={cn(
              mono,
              "text-card-title leading-none font-medium text-ink",
            )}
          >
            <SlidingNumber value={chances[position] ?? chances[last]} />%
          </span>
        </p>
      </div>
      <div className="mt-4">
        <WinningChances
          chances={chances}
          mistakes={mistakes}
          position={position}
          onSelect={onSelect}
        />
      </div>
      {mistakes.length > 0 && (
        <p className="mt-2 text-small text-muted">
          Shapes mark the moves to look at.
        </p>
      )}
    </Card>
  );
}
