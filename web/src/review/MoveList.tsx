import { useId, type ComponentProps } from "react";
import { Card } from "@/components/Card";
import { Mono, mono } from "@/components/Mono";
import { sectionTitle } from "@/components/printStyles";
import { SeverityMark } from "@/components/SeverityMark";
import type { FlaggedMove } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { tipText } from "./labels";
import { useTip } from "./MoveTip";
import type { Replay } from "./position";
import { insetRing } from "./styles";

const MOVE_BUTTON = cn(
  mono,
  "inline-flex min-h-11 min-w-11 items-center justify-start gap-0.5 rounded-sm px-1.5 whitespace-nowrap text-[0.8125rem] font-normal text-ink sm:text-sm",
  "transition-colors duration-120 hover:bg-ink/8 motion-reduce:transition-none",
  insetRing,
);
const CURRENT = "bg-cobalt text-on-cobalt hover:bg-cobalt";

type MoveProps = {
  san: string;
  halfMove: number;
  current: boolean;
  onSelect: (position: number) => void;
};

function MoveButton({
  san,
  halfMove,
  current,
  onSelect,
  mistake,
  ...rest
}: MoveProps & { mistake?: FlaggedMove } & Omit<
    ComponentProps<"button">,
    "onSelect"
  >) {
  return (
    <button
      type="button"
      className={cn(MOVE_BUTTON, current && CURRENT)}
      aria-current={current ? "true" : undefined}
      onClick={() => onSelect(halfMove)}
      {...rest}
    >
      {san}
      {mistake && (
        <SeverityMark
          severity={mistake.severity}
          hideWord
          inherit={current}
          size={10}
          className="ml-0.5 [&>[aria-hidden]]:flex-row-reverse"
        />
      )}
    </button>
  );
}

function FlaggedMoveButton(props: MoveProps & { mistake: FlaggedMove }) {
  const { trigger, tip } = useTip(tipText(props.mistake));
  return (
    <>
      <MoveButton {...props} {...trigger} />
      {tip}
    </>
  );
}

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
  const shared = {
    san: replayed.sans[halfMove - 1],
    halfMove,
    current: position === halfMove,
    onSelect,
  };
  const mistake = mistakes.find((m) => m.half_move === halfMove);
  return mistake ? (
    <FlaggedMoveButton {...shared} mistake={mistake} />
  ) : (
    <MoveButton {...shared} />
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
  const headingId = useId();
  const fullMoves = Array.from(
    { length: Math.ceil(replayed.sans.length / 2) },
    (_, index) => index + 1,
  );

  return (
    <Card as="section" aria-labelledby={headingId} className="pb-4">
      <h2 id={headingId} className={sectionTitle}>
        Moves
      </h2>
      <ol className="mt-2 grid grid-cols-[repeat(auto-fill,minmax(140px,1fr))] gap-x-3">
        {fullMoves.map((number) => (
          <li
            key={number}
            className="grid grid-cols-[26px_minmax(max-content,1fr)_minmax(max-content,1fr)] items-center border-b border-line"
          >
            <Mono className="text-small text-muted">{number}.</Mono>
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
    </Card>
  );
}
