import { useId, useState } from "react";
import { Card, CardInset } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { sectionTitle } from "@/components/printStyles";
import { SeverityMark } from "@/components/SeverityMark";
import type { FlaggedMove } from "@/lib/endpoints";
import { AccordionRow } from "./AccordionRow";
import { Explain } from "./Explain";
import { HumanLine } from "./HumanLine";
import {
  chanceSwing,
  flaggedMoveName,
  moveName,
  splitExplanation,
} from "./labels";
import { currentMistake, positionBefore, type Replay } from "./position";

function Entry({
  gameId,
  explainable,
  mistake,
  rating,
}: {
  gameId: string;
  explainable: boolean;
  mistake: FlaggedMove;
  rating: number | null;
}) {
  const { lead, better } = splitExplanation(mistake.explanation);

  return (
    <div className="grid gap-3">
      {lead && <p className="max-w-[52ch]">{lead}</p>}
      <Explain gameId={gameId} mistake={mistake} available={explainable} />
      <CardInset className="flex justify-between gap-4 text-small">
        <span>Your winning chance</span>
        <Mono className="font-medium whitespace-nowrap">
          {chanceSwing(mistake)}
        </Mono>
      </CardInset>
      {better && (
        <p>
          Better was{" "}
          <Mono className="font-medium text-cobalt">
            {moveName(mistake.half_move, better)}
          </Mono>
          .
        </p>
      )}
      <HumanLine moves={mistake.human_moves} rating={rating} />
    </div>
  );
}

type Closed = { halfMove: number; position: number };

export function FlaggedMoves({
  gameId,
  explainable,
  mistakes,
  replayed,
  position,
  rating,
  onSelect,
}: {
  gameId: string;
  explainable: boolean;
  mistakes: readonly FlaggedMove[];
  replayed: Replay;
  position: number;
  rating: number | null;
  onSelect: (position: number) => void;
}) {
  const headingId = useId();
  const [closed, setClosed] = useState<Closed | null>(null);
  const current = mistakes[currentMistake(mistakes, position)];
  const openHalfMove =
    current &&
    !(closed?.halfMove === current.half_move && closed.position === position)
      ? current.half_move
      : null;

  function toggle(mistake: FlaggedMove, open: boolean) {
    if (open) {
      setClosed({ halfMove: mistake.half_move, position });
      return;
    }
    setClosed(null);
    onSelect(positionBefore(mistake));
  }

  return (
    <Card as="section" aria-labelledby={headingId}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id={headingId} className={sectionTitle}>
          Moves to look at
        </h2>
        <p className="text-small text-muted">
          <Mono>{mistakes.length}</Mono> flagged
        </p>
      </div>
      <ul className="mt-2 border-t border-line" data-accordion="">
        {mistakes.map((mistake) => {
          const open = mistake.half_move === openHalfMove;
          return (
            <AccordionRow
              key={mistake.half_move}
              label={<SeverityMark severity={mistake.severity} />}
              move={flaggedMoveName(mistake, replayed)}
              swing={chanceSwing(mistake)}
              open={open}
              onToggle={() => toggle(mistake, open)}
            >
              <Entry
                gameId={gameId}
                explainable={explainable}
                mistake={mistake}
                rating={rating}
              />
            </AccordionRow>
          );
        })}
      </ul>
    </Card>
  );
}
