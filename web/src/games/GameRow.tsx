import { Link } from "@tanstack/react-router";
import { RefreshCw } from "lucide-react";
import { useEffect, useRef } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { Button } from "@/components/ui/button";
import { apiMessage, reviewFailureMessage } from "@/lib/apiMessages";
import { isReviewing, type Game } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { reviewWords } from "@/lib/vocab";
import { Counts } from "./Counts";
import { countParts, countsText, describeGame, gameParts } from "./describe";
import { phoneTarget, quietButton } from "./styles";
import { REVIEW_LIMIT_REACHED, useReview } from "./useReview";

const reviewCell =
  "col-span-2 col-start-1 row-start-3 mt-2 text-sm md:col-span-1 md:col-start-3 md:row-span-2 md:row-start-1 md:mt-0 md:max-w-52 md:self-center md:pl-4 md:text-right";
const noteCell =
  "col-span-full row-start-4 mt-1 text-sm md:col-span-3 md:col-start-2 md:row-start-3 md:mt-2";

function ReviewLine({ game }: { game: Game }) {
  const { analysis_status: status, counts } = game;
  if (status === "queued" || status === "running") {
    return (
      <p
        className={cn(
          reviewCell,
          "flex items-center gap-2 text-muted-foreground md:justify-end",
        )}
      >
        {status === "running" && (
          <RefreshCw aria-hidden="true" className="size-4" />
        )}
        {reviewWords[status]}
      </p>
    );
  }
  if (status === "failed") {
    return (
      <p className={cn(reviewCell, "font-semibold text-destructive")}>
        Review failed. {reviewFailureMessage(game.analysis_error)}
      </p>
    );
  }
  if (counts && countParts(counts).length > 0) {
    return (
      <Counts counts={counts} className={cn(reviewCell, "md:justify-end")} />
    );
  }
  return (
    <p className={cn(reviewCell, "text-muted-foreground")}>
      {counts ? countsText(counts) : "Not reviewed"}
    </p>
  );
}

function SideMark({ black }: { black: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "size-3 shrink-0 border-[1.5px] border-current",
        black && "bg-current",
      )}
    />
  );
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
    <li className="relative grid grid-cols-[3.75rem_minmax(0,1fr)_auto] gap-y-1 border-b bg-paper px-3 pt-3 pb-4 transition-colors hover:bg-accent md:grid-cols-[4.5rem_minmax(0,1fr)_auto_auto] md:px-2 md:py-3">
      <span
        aria-hidden="true"
        className={cn(
          "col-start-1 row-span-2 row-start-1 self-start pt-0.5 text-lg/[1.1] font-extrabold tracking-[0.005em] font-stretch-[68%] md:text-[1.375rem]/[1.1]",
          game.result !== "win" && "text-muted-foreground",
        )}
      >
        {result}
      </span>
      <Link
        ref={link}
        to="/games/$gameId"
        params={{ gameId: game.id }}
        className="col-span-2 col-start-2 row-start-1 block font-semibold outline-none after:absolute after:inset-0 focus-visible:after:-outline-offset-4 focus-visible:after:outline-2 focus-visible:after:outline-ring max-md:text-sm md:col-span-1"
      >
        <span className="sr-only">{summary}</span>
        <span
          aria-hidden="true"
          className="flex flex-wrap items-center gap-x-4 max-md:gap-x-3"
        >
          <span className="inline-flex items-center gap-1.5">
            <SideMark black={game.user_color === "black"} />
            {side}
          </span>
          <span>{timeClass}</span>
          <span>{ratings}</span>
          <span className="font-medium text-muted-foreground">{day}</span>
        </span>
      </Link>
      {game.opening && (
        <p className="col-span-2 col-start-2 row-start-2 text-sm text-muted-foreground max-md:truncate md:col-span-1">
          {game.opening.name}
        </p>
      )}
      <ReviewLine game={game} />
      {canReview && (
        <Button
          variant={failed ? "outline" : "default"}
          size="sm"
          className={cn(
            "relative col-start-3 row-start-3 mt-2 ml-3 self-center px-4 font-semibold md:col-start-4 md:row-span-2 md:row-start-1 md:mt-0",
            failed && quietButton,
            phoneTarget,
          )}
          aria-label={`${label}: ${summary}`}
          disabled={paused || review.isPending}
          onClick={() => {
            link.current?.focus();
            review.mutate();
          }}
        >
          {label}
        </Button>
      )}
      {paused && review.error?.code === REVIEW_LIMIT_REACHED && (
        <p className={cn(noteCell, "text-muted-foreground")}>
          {apiMessage(REVIEW_LIMIT_REACHED)}
        </p>
      )}
      {review.error && review.error.code !== REVIEW_LIMIT_REACHED && (
        <div className={noteCell}>
          <FailureNotice error={review.error} />
        </div>
      )}
    </li>
  );
}
