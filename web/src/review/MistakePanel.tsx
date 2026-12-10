import { useId } from "react";
import { Button } from "@/components/ui/button";
import type { FlaggedMove } from "@/lib/endpoints";
import { HumanLine } from "./HumanLine";
import { chancesText, mistakeTitle, severityName } from "./labels";
import {
  currentMistake,
  nextMistake,
  previousMistake,
  type Replay,
} from "./position";

export function MistakePanel({
  mistakes,
  replayed,
  position,
  rating,
  onSelect,
}: {
  mistakes: readonly FlaggedMove[];
  replayed: Replay;
  position: number;
  rating: number | null;
  onSelect: (position: number) => void;
}) {
  const index = currentMistake(mistakes, position);
  const mistake = mistakes[index];
  const previous = previousMistake(mistakes, position);
  const next = nextMistake(mistakes, position);
  const headingId = useId();

  return (
    <section aria-labelledby={headingId} className="grid content-start gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={headingId} className="font-semibold">
          Your mistakes ({mistakes.length})
        </h2>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            className="h-11 min-w-11"
            aria-label="Previous mistake"
            disabled={previous === undefined}
            onClick={() => previous !== undefined && onSelect(previous)}
          >
            &lt;
          </Button>
          <span>
            {index + 1} of {mistakes.length}
          </span>
          <Button
            variant="outline"
            className="h-11 min-w-11"
            aria-label="Next mistake"
            disabled={next === undefined}
            onClick={() => next !== undefined && onSelect(next)}
          >
            &gt;
          </Button>
        </div>
      </div>
      {mistake ? (
        <div className="grid gap-1">
          <p className="flex flex-wrap items-baseline justify-between gap-2">
            <span className="font-medium">
              {mistakeTitle(mistake, replayed)}
            </span>
            <span className="text-sm font-semibold uppercase">
              {severityName(mistake.severity)}
            </span>
          </p>
          <p>{mistake.explanation}</p>
          <HumanLine moves={mistake.human_moves} rating={rating} />
          <p className="text-sm">{chancesText(mistake)}</p>
        </div>
      ) : (
        <p>Use the arrows to see your mistakes.</p>
      )}
    </section>
  );
}
