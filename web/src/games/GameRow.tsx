import { Link } from "@tanstack/react-router";
import { useEffect, useRef } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { Button } from "@/components/ui/button";
import { apiMessage, reviewFailureMessage } from "@/lib/apiMessages";
import { isReviewing, type Game } from "@/lib/endpoints";
import { reviewWords } from "@/lib/vocab";
import { countsText, describeGame } from "./describe";
import { REVIEW_LIMIT_REACHED, useReview } from "./useReview";

function reviewLine(game: Game) {
  if (game.analysis_status === "queued") return reviewWords.queued;
  if (game.analysis_status === "running") return reviewWords.running;
  if (game.analysis_status === "failed") {
    return `Review failed. ${reviewFailureMessage(game.analysis_error)}`;
  }
  return game.counts ? countsText(game.counts) : "Not reviewed";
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

  useEffect(() => {
    if (autoFocus) link.current?.focus();
  }, [autoFocus]);

  const failed = game.analysis_status === "failed";
  const canReview = failed || (!isReviewing(game) && !game.counts);
  const label = failed ? "Try again" : "Review";

  return (
    <li className="relative rounded-md border p-3 hover:bg-accent has-[a:focus-visible]:ring-[3px] has-[a:focus-visible]:ring-ring">
      <div className="flex items-start justify-between gap-4">
        <div className="grid min-w-0 gap-1">
          <Link
            ref={link}
            to="/games/$gameId"
            params={{ gameId: game.id }}
            className="font-medium outline-none after:absolute after:inset-0"
          >
            {summary}
          </Link>
          {game.opening && (
            <p className="text-sm max-md:truncate">{game.opening.name}</p>
          )}
          <p className="text-sm">{reviewLine(game)}</p>
        </div>
        {canReview && (
          <Button
            variant="outline"
            size="sm"
            className="relative shrink-0 max-md:h-11"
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
      </div>
      {paused && review.error?.code === REVIEW_LIMIT_REACHED && (
        <p className="mt-2 text-sm">{apiMessage(REVIEW_LIMIT_REACHED)}</p>
      )}
      {review.error && review.error.code !== REVIEW_LIMIT_REACHED && (
        <div className="mt-2">
          <FailureNotice error={review.error} />
        </div>
      )}
    </li>
  );
}
