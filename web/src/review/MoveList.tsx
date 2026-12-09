import { useEffect, useId, useRef } from "react";
import { Button } from "@/components/ui/button";
import type { FlaggedMove } from "@/lib/endpoints";
import { severityName } from "./labels";
import type { Replay } from "./position";

const MARKS = { inaccuracy: "?!", mistake: "?", blunder: "??" } as const;

function Move({
  replayed,
  mistakes,
  halfMove,
  position,
  onSelect,
}: {
  replayed: Replay;
  mistakes: readonly FlaggedMove[];
  halfMove: number;
  position: number;
  onSelect: (position: number) => void;
}) {
  const san = replayed.sans[halfMove - 1];
  const mistake = mistakes.find((m) => m.half_move === halfMove);
  const current = position === halfMove;

  return (
    <Button
      variant={current ? "default" : "ghost"}
      size="sm"
      className="h-9 px-2"
      aria-current={current ? "true" : undefined}
      onClick={() => onSelect(halfMove)}
    >
      {san}
      {mistake && (
        <>
          <span aria-hidden="true">{MARKS[mistake.severity]}</span>
          <span className="sr-only"> {severityName(mistake.severity)}</span>
        </>
      )}
    </Button>
  );
}

export function MoveList({
  replayed,
  mistakes,
  position,
  onSelect,
}: {
  replayed: Replay;
  mistakes: readonly FlaggedMove[];
  position: number;
  onSelect: (position: number) => void;
}) {
  const list = useRef<HTMLOListElement>(null);
  const headingId = useId();
  const fullMoves = Array.from(
    { length: Math.ceil(replayed.sans.length / 2) },
    (_, index) => index + 1,
  );

  useEffect(() => {
    const box = list.current;
    const item = box?.querySelector<HTMLElement>("[aria-current]");
    if (!box || !item) return;
    const top = item.offsetTop;
    const bottom = top + item.offsetHeight;
    if (top < box.scrollTop) box.scrollTop = top;
    else if (bottom > box.scrollTop + box.clientHeight) {
      box.scrollTop = bottom - box.clientHeight;
    }
  }, [position]);

  return (
    <section aria-labelledby={headingId} className="grid content-start gap-2">
      <h2 id={headingId} className="font-semibold">
        Moves
      </h2>
      <ol
        ref={list}
        className="relative flex flex-wrap gap-x-3 gap-y-1 md:max-h-56 md:overflow-y-auto"
      >
        {fullMoves.map((number) => (
          <li key={number} className="flex items-center gap-1">
            <span className="text-sm">{number}.</span>
            {[2 * number - 1, 2 * number]
              .filter((halfMove) => halfMove <= replayed.sans.length)
              .map((halfMove) => (
                <Move
                  key={halfMove}
                  replayed={replayed}
                  mistakes={mistakes}
                  halfMove={halfMove}
                  position={position}
                  onSelect={onSelect}
                />
              ))}
          </li>
        ))}
      </ol>
    </section>
  );
}
