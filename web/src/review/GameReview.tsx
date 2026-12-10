import { Link } from "@tanstack/react-router";
import { useCallback, useMemo, useState } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { describeGame } from "@/games/describe";
import type { ApiError } from "@/lib/api";
import { isReviewing, type GameDetail } from "@/lib/endpoints";
import { useEnded } from "@/lib/useEnded";
import { textLink } from "@/lib/utils";
import { siteNames, timeClassLabel } from "@/lib/vocab";
import { Board } from "./Board";
import { Controls } from "./Controls";
import { originalGameUrl } from "./gameLink";
import { humanArrowText, positionLabel, unplayedMessage } from "./labels";
import { MistakePanel } from "./MistakePanel";
import { MoveList } from "./MoveList";
import { OpeningLine } from "./OpeningLine";
import {
  boardView,
  clampPosition,
  lastPosition,
  openingPosition,
  playableMistakes,
  replay,
} from "./position";
import { ReviewAgain } from "./ReviewAgain";
import { ReviewStatus } from "./ReviewStatus";
import { useArrowKeys } from "./useArrowKeys";
import { WinningChances } from "./WinningChances";

function JudgedLine({ game }: { game: GameDetail }) {
  if (game.goal)
    return <p>Judged against your goal of {game.goal.goal_rating}</p>;
  return (
    <p>
      No goal set for {siteNames[game.site]}{" "}
      {timeClassLabel(game.site, game.time_class)}.{" "}
      <Link to="/settings" className={textLink}>
        Set a goal
      </Link>
    </p>
  );
}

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
  const url = originalGameUrl(game.site, game.external_id);
  const problem = unplayedMessage(replayed);

  return (
    <div className="grid gap-4">
      <Link to="/games" className={textLink}>
        <span aria-hidden="true">&lt; </span>Games
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-2 [&>h1]:mb-0">
        <PageHeading>{describeGame(game)}</PageHeading>
        {url && (
          <Button asChild variant="outline" size="sm">
            <a href={url} target="_blank" rel="noopener noreferrer">
              View on {siteNames[game.site]}
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          </Button>
        )}
      </div>
      <OpeningLine game={game} />
      {reviewed && <JudgedLine game={game} />}
      {problem && <p role="alert">{problem}</p>}
      {failure && <FailureNotice error={failure} onRetry={onRetry} />}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="min-w-0 md:col-start-1 md:row-start-1">
          <Board
            view={view}
            label={`Chess board. ${label}${view.human ? ` ${humanArrowText(view.human.san)}` : ""}`}
            caption={label}
            orientation={orientation}
          />
        </div>
        <div className="md:col-start-1 md:row-start-2">
          <Controls
            position={position}
            last={last}
            onSelect={select}
            onFlip={() => setFlipped(!flipped)}
          />
        </div>
        <div className="md:col-start-2 md:row-start-1">
          {!reviewed ? (
            <ReviewStatus game={game} />
          ) : game.flagged.length === 0 ? (
            <p>No mistakes at your goal level</p>
          ) : (
            <div className="grid gap-4">
              <MistakePanel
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
        {reviewed && (
          <div className="min-w-0 md:col-span-2 md:row-start-3">
            <h2 className="mb-2 font-semibold">Winning chances</h2>
            <WinningChances
              chances={game.win_chances.slice(0, last + 1)}
              mistakes={mistakes}
              position={position}
              onSelect={select}
            />
          </div>
        )}
        <div className="min-w-0 md:col-start-2 md:row-start-2">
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
  );
}
