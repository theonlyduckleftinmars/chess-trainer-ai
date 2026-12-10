import { Link } from "@tanstack/react-router";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { describeGame } from "@/games/describe";
import type { ApiError } from "@/lib/api";
import { isReviewing, type GameDetail } from "@/lib/endpoints";
import { useEnded } from "@/lib/useEnded";
import { cn } from "@/lib/utils";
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
  keyRowsFor,
  lastPosition,
  openingPosition,
  playableMistakes,
  replay,
} from "./position";
import { ReviewAgain } from "./ReviewAgain";
import { ReviewStatus } from "./ReviewStatus";
import {
  ICON_STROKE,
  iconWithText,
  link,
  notice,
  panel,
  quietButton,
  sectionTitle,
} from "./styles";
import { useArrowKeys } from "./useArrowKeys";
import { WinningChances } from "./WinningChances";

export function BackLink() {
  return (
    <Link
      to="/games"
      className={cn(
        link,
        "inline-flex min-h-11 items-center gap-2 no-underline hover:underline",
      )}
    >
      <ArrowLeft
        aria-hidden="true"
        className="size-5"
        strokeWidth={ICON_STROKE}
      />
      Games
    </Link>
  );
}

function JudgedLine({ game }: { game: GameDetail }) {
  if (game.goal) {
    return (
      <p className="text-lg">
        Judged against your goal of{" "}
        <span className="text-[1.75rem] leading-none font-extrabold text-spot font-stretch-[68%]">
          {game.goal.goal_rating}
        </span>
      </p>
    );
  }
  return (
    <p>
      No goal set for {siteNames[game.site]}{" "}
      {timeClassLabel(game.site, game.time_class)}.{" "}
      <Link to="/settings" className={link}>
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
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <BackLink />
        {url && (
          <Button
            asChild
            variant="outline"
            className={cn(quietButton, iconWithText)}
          >
            <a href={url} target="_blank" rel="noopener noreferrer">
              View on {siteNames[game.site]}
              <ExternalLink
                aria-hidden="true"
                className="size-5"
                strokeWidth={ICON_STROKE}
              />
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          </Button>
        )}
      </div>
      <div className="[&>h1]:mb-0">
        <PageHeading>{describeGame(game)}</PageHeading>
      </div>
      {(reviewed || game.opening) && (
        <div className="grid gap-2">
          {reviewed && <JudgedLine game={game} />}
          <OpeningLine game={game} />
        </div>
      )}
      {problem && (
        <p
          role="alert"
          className={cn(notice, "font-semibold text-destructive")}
        >
          {problem}
        </p>
      )}
      {failure && (
        <div className={notice}>
          <FailureNotice error={failure} onRetry={onRetry} />
        </div>
      )}
      <div className="grid items-start gap-4 md:grid-cols-2 md:gap-x-6">
        <div className="min-w-0 md:col-start-1 md:row-span-2 md:row-start-1">
          <Board
            view={view}
            label={`Chess board. ${label}${view.human ? ` ${humanArrowText(view.human.san)}` : ""}`}
            caption={label}
            orientation={orientation}
            keyRows={keyRowsFor(mistakes)}
          />
        </div>
        <div className="md:col-start-1 md:row-start-3">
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
            <p className={panel}>No mistakes at your goal level</p>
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
          <div className="grid min-w-0 gap-2 md:col-span-2 md:row-start-4">
            <h2 className={sectionTitle}>Winning chances</h2>
            <WinningChances
              chances={game.win_chances.slice(0, last + 1)}
              mistakes={mistakes}
              position={position}
              onSelect={select}
            />
          </div>
        )}
        <div className="min-w-0 md:col-start-2 md:row-span-2 md:row-start-2">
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
