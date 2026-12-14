import { Link } from "@tanstack/react-router";
import { Check, Hourglass, RefreshCw, TriangleAlert } from "lucide-react";
import { useEffect, useId, useRef, type ReactNode } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { Mono } from "@/components/Mono";
import { SideMark } from "@/components/SideMark";
import { ArrowGlyph } from "@/components/ui/button";
import { apiMessage, reviewFailureMessage } from "@/lib/apiMessages";
import { isReviewing, type Game } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { reviewWords } from "@/lib/vocab";
import { Counts } from "./Counts";
import { inCard } from "./inCard";
import { countParts, describeGame, gameParts } from "./describe";
import { REVIEW_LIMIT_REACHED, useReview } from "./useReview";

const endCell =
  "col-start-2 flex min-h-6 flex-wrap items-center gap-x-4 gap-y-1 text-small @min-[44rem]/rows:col-start-3 @min-[44rem]/rows:min-h-11 @min-[44rem]/rows:row-start-1 @min-[44rem]/rows:justify-end @min-[44rem]/rows:text-right";
const noteCell = "col-[2/-1] text-small";

function Status({
  icon,
  className,
  children,
}: {
  icon?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <p className={cn("inline-flex items-center gap-1.5", className)}>
      {icon}
      {children}
    </p>
  );
}

function ReviewStatus({ game }: { game: Game }) {
  const { analysis_status: status, counts } = game;
  if (status === "queued") {
    return (
      <Status
        className="text-muted"
        icon={<Hourglass aria-hidden="true" className="size-[15px]" />}
      >
        {reviewWords.queued}
      </Status>
    );
  }
  if (status === "running") {
    return (
      <Status
        className="text-muted"
        icon={<RefreshCw aria-hidden="true" className="size-[15px]" />}
      >
        {reviewWords.running}
      </Status>
    );
  }
  if (status === "failed") {
    return (
      <Status
        className={cn("font-medium", "text-error-ink")}
        icon={<TriangleAlert aria-hidden="true" className="size-[15px]" />}
      >
        Review failed.
      </Status>
    );
  }
  if (counts && countParts(counts).length > 0) {
    return (
      <Counts
        counts={counts}
        className="gap-x-4 @min-[44rem]/rows:justify-end"
      />
    );
  }
  if (counts) {
    return (
      <Status
        className="text-muted"
        icon={<Check aria-hidden="true" className="size-[15px]" />}
      >
        No mistakes
      </Status>
    );
  }
  return <Status className="text-muted">Not reviewed</Status>;
}

export function GameRow({
  game,
  paused,
  autoFocus,
  onLimitReached,
}: {
  game: Game;
  paused: boolean;
  autoFocus: boolean;
  onLimitReached: () => void;
}) {
  const link = useRef<HTMLAnchorElement>(null);
  const reason = useId();
  const review = useReview(game.id, onLimitReached);
  const summary = describeGame(game);
  const { result, side, timeClass, ratings, day } = gameParts(game);

  useEffect(() => {
    if (autoFocus) link.current?.focus();
  }, [autoFocus]);

  const failed = game.analysis_status === "failed";
  const canReview = failed || (!isReviewing(game) && !game.counts);
  const label = failed ? "Try again" : "Review";

  return (
    <li className="relative grid grid-cols-[3rem_minmax(0,1fr)] gap-x-4 gap-y-1 border-b border-line px-4 pt-2 pb-4 last:border-b-0 @min-[32rem]/rows:grid-cols-[3.5rem_minmax(0,1fr)] @min-[32rem]/rows:px-6 @min-[44rem]/rows:grid-cols-[3.5rem_minmax(0,1fr)_auto]">
      <span
        aria-hidden="true"
        className={cn(
          "col-start-1 row-start-1 flex min-h-11 items-center font-medium leading-6",
          game.result !== "win" && "text-muted",
        )}
      >
        {result}
      </span>
      <div className="col-start-2 row-start-1 min-w-0">
        <Link
          ref={link}
          to="/games/$gameId"
          params={{ gameId: game.id }}
          className="flex min-h-11 flex-wrap content-center items-center gap-x-4 font-medium leading-6 text-ink outline-none after:absolute after:inset-0 hover:underline hover:decoration-line-strong hover:underline-offset-4 focus-visible:after:-outline-offset-4 focus-visible:after:outline-2 focus-visible:after:outline-cobalt"
        >
          <span className="sr-only">{summary}</span>
          <span aria-hidden="true" className="inline-flex items-center gap-1.5">
            <SideMark black={game.user_color === "black"} />
            {side}
          </span>
          <span aria-hidden="true">{timeClass}</span>
          <Mono aria-hidden="true">{ratings}</Mono>
          <span aria-hidden="true">{day}</span>
        </Link>
        {game.opening && (
          <p className="-mt-1.5 text-small leading-5 text-muted">
            {game.opening.name}
          </p>
        )}
      </div>
      <div className={endCell}>
        <ReviewStatus game={game} />
        {canReview && (
          <FormButton
            variant="secondary"
            className="relative text-sm"
            aria-label={`${label}: ${summary}`}
            aria-describedby={failed ? reason : undefined}
            disabled={paused}
            busy={review.isPending}
            onClick={() => {
              link.current?.focus();
              review.mutate();
            }}
          >
            {label}
            {!review.isPending && <ArrowGlyph />}
          </FormButton>
        )}
      </div>
      {failed && (
        <p id={reason} className={cn(noteCell, "text-error-ink")}>
          {reviewFailureMessage(game.analysis_error)}
        </p>
      )}
      {paused && review.error?.code === REVIEW_LIMIT_REACHED && (
        <p className={cn(noteCell, "text-muted")}>
          {apiMessage(REVIEW_LIMIT_REACHED)}
        </p>
      )}
      {review.error && review.error.code !== REVIEW_LIMIT_REACHED && (
        <div className={noteCell}>
          <FailureNotice error={review.error} className={inCard} />
        </div>
      )}
    </li>
  );
}
