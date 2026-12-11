import { useEffect, useId, useRef } from "react";
import { sectionTitle } from "@/components/printStyles";
import { Button } from "@/components/ui/button";
import type { FlaggedMove } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { severityMark, severityName } from "./labels";
import type { Replay } from "./position";
import { insetRing } from "./styles";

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
      className={cn(
        "h-11 min-w-11 justify-start gap-0.5 rounded-md px-3 font-[550] md:rounded-none",
        insetRing,
      )}
      aria-current={current ? "true" : undefined}
      onClick={() => onSelect(halfMove)}
    >
      {san}
      {mistake && (
        <>
          <span
            aria-hidden="true"
            className={cn(
              "text-sm font-extrabold tracking-[-0.02em]",
              !current && "text-destructive",
            )}
          >
            {severityMark[mistake.severity]}
          </span>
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
      <h2 id={headingId} className={sectionTitle}>
        Moves
      </h2>
      <ol
        ref={list}
        className="relative flex flex-wrap items-center md:block md:max-h-96 md:overflow-y-auto md:border-t md:bg-paper"
      >
        {fullMoves.map((number) => (
          <li
            key={number}
            className="flex items-center md:grid md:grid-cols-[2.5rem_1fr_1fr] md:border-b"
          >
            <span className="pr-1 pl-2 text-sm text-muted-foreground md:flex md:h-full md:items-center md:bg-background md:pl-3">
              {number}.
            </span>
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
