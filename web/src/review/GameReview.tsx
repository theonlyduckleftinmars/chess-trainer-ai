import { LazyMotion } from "motion/react";
import { useCallback, useMemo, useState } from "react";
import { Card } from "@/components/Card";
import { FailureNotice } from "@/components/FailureNotice";
import { notice } from "@/components/printStyles";
import type { ApiError } from "@/lib/api";
import { isReviewing, type GameDetail } from "@/lib/endpoints";
import { useEnded } from "@/lib/useEnded";
import { cn } from "@/lib/utils";
import { Board } from "./Board";
import { ChancesCard } from "./ChancesCard";
import { Controls } from "./Controls";
import { FlaggedMoves } from "./FlaggedMoves";
import {
  humanArrowText,
  positionLabel,
  shortCaption,
  unplayedMessage,
} from "./labels";
import { loadFeatures } from "./motion";
import { MoveList } from "./MoveList";
import {
  boardView,
  clampPosition,
  lastPosition,
  openingPosition,
  playableMistakes,
  replay,
} from "./position";
import { ReviewAgain } from "./ReviewAgain";
import { ReviewHeader } from "./ReviewHeader";
import { ReviewKey } from "./ReviewKey";
import { ReviewStatus } from "./ReviewStatus";
import { useArrowKeys } from "./useArrowKeys";

export function GameReview({
  game,
  failure,
  onRetry,
}: {
  game: GameDetail;
  failure: ApiError | null;
  onRetry: () => void;
}) {
  const replayed = useMemo(() => replay(game.moves), [game.moves]);
  const reviewed =
    game.analysis_status === "done" && game.win_chances.length > 0;
  const mistakes = useMemo(
    () => (reviewed ? playableMistakes(game.flagged, replayed) : []),
    [reviewed, game.flagged, replayed],
  );
  const [chosen, setChosen] = useState<number>();
  const [flipped, setFlipped] = useState(false);
  const reviewEnded = useEnded(isReviewing(game));

  const last = lastPosition(replayed);
  const position = clampPosition(
    chosen ?? openingPosition(mistakes, replayed),
    replayed,
  );
  const select = useCallback(
    (next: number) => setChosen(clampPosition(next, replayed)),
    [replayed],
  );
  useArrowKeys(
    useCallback(() => select(position - 1), [select, position]),
    useCallback(() => select(position + 1), [select, position]),
  );

  const label = positionLabel(replayed, mistakes, position, game.user_color);
  const view = boardView(replayed, mistakes, position);
  const orientation =
    (game.user_color === "white") !== flipped ? "white" : "black";
  const problem = unplayedMessage(replayed);

  return (
    <LazyMotion features={loadFeatures}>
      <div className="grid gap-4">
        <ReviewHeader game={game} reviewed={reviewed} />
        {problem && (
          <p
            role="alert"
            className={cn(notice, "font-semibold text-destructive")}
          >
            {problem}
          </p>
        )}
        {failure && <FailureNotice error={failure} onRetry={onRetry} />}
        <div className="mt-2 grid items-start gap-6 lg:mt-4 lg:grid-cols-[minmax(0,600px)_minmax(360px,1fr)] lg:grid-rows-[auto_auto_1fr_auto] lg:gap-x-12">
          <div className="grid min-w-0 gap-3 lg:col-start-1 lg:row-span-2 lg:row-start-1">
            <Board
              view={view}
              label={`Chess board. ${label}${view.human ? ` ${humanArrowText(view.human.san)}` : ""}`}
              caption=""
              orientation={orientation}
              keyRows={[]}
            />
            <Controls
              position={position}
              last={last}
              caption={shortCaption(replayed, mistakes, position)}
              onSelect={select}
              onFlip={() => setFlipped(!flipped)}
            />
          </div>
          <div className="min-w-0 lg:col-start-2 lg:row-start-1">
            {!reviewed ? (
              <ReviewStatus game={game} />
            ) : game.flagged.length === 0 ? (
              <Card>
                <p>No mistakes at your goal level</p>
              </Card>
            ) : (
              <div className="grid gap-4">
                <FlaggedMoves
                  gameId={game.id}
                  explainable={game.llm_available}
                  mistakes={mistakes}
                  replayed={replayed}
                  position={position}
                  rating={game.human_rating}
                  onSelect={select}
                />
                {game.review_outdated && game.goal && (
                  <ReviewAgain gameId={game.id} />
                )}
              </div>
            )}
          </div>
          <ReviewKey
            mistakes={mistakes}
            className="min-w-0 lg:col-start-1 lg:row-start-3"
          />
          {reviewed && (
            <div className="min-w-0 lg:col-span-2 lg:row-start-4">
              <ChancesCard
                chances={game.win_chances.slice(0, last + 1)}
                mistakes={mistakes}
                position={position}
                onSelect={select}
              />
            </div>
          )}
          <div className="min-w-0 lg:col-start-2 lg:row-span-2 lg:row-start-2">
            <MoveList
              replayed={replayed}
              mistakes={mistakes}
              position={position}
              onSelect={select}
            />
          </div>
        </div>
        <p role="status" className="sr-only">
          {label}
        </p>
        <p role="status" className="sr-only">
          {isReviewing(game)
            ? "Reviewing this game."
            : reviewEnded > 0 && reviewed
              ? "Review finished."
              : ""}
        </p>
      </div>
    </LazyMotion>
  );
}
