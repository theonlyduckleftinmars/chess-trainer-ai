import { FailureNotice } from "@/components/FailureNotice";
import { Button } from "@/components/ui/button";
import { LimitLine } from "@/games/LimitLine";
import { useReviewLimit } from "@/games/useReviewLimit";
import { REVIEW_LIMIT_REACHED } from "@/games/useReview";
import { reviewFailureMessage } from "@/lib/apiMessages";
import { isReviewing, type GameDetail } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { reviewWords } from "@/lib/vocab";
import { notice, panel, phoneTarget } from "./styles";
import { useStartReview } from "./useStartReview";

export function StartReview({
  gameId,
  className,
  children,
}: {
  gameId: string;
  className: string;
  children: string;
}) {
  const limit = useReviewLimit();
  const start = useStartReview(gameId, limit.reach);

  return (
    <>
      <Button
        className={cn(phoneTarget, className)}
        disabled={start.isPending || limit.reached}
        aria-busy={start.isPending || undefined}
        onClick={() => start.mutate()}
      >
        {children}
      </Button>
      <LimitLine reached={limit.reached} />
      {start.error && start.error.code !== REVIEW_LIMIT_REACHED && (
        <div className={notice}>
          <FailureNotice error={start.error} />
        </div>
      )}
    </>
  );
}

export function ReviewStatus({ game }: { game: GameDetail }) {
  const failed = game.analysis_status === "failed";

  if (isReviewing(game)) {
    return (
      <p aria-busy="true" className={panel}>
        {game.analysis_status === "queued"
          ? reviewWords.queued
          : `${reviewWords.running} this takes a minute or two`}
      </p>
    );
  }
  return (
    <div className={cn(panel, "grid content-start justify-items-start gap-3")}>
      {failed && (
        <p role="alert" className="font-semibold text-destructive">
          Review failed. {reviewFailureMessage(game.analysis_error)}
        </p>
      )}
      <StartReview gameId={game.id} className="focus-visible:ring-offset-paper">
        {failed ? "Try again" : "Review this game"}
      </StartReview>
    </div>
  );
}
