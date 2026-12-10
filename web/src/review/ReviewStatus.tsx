import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { LimitLine } from "@/games/LimitLine";
import { useReviewLimit } from "@/games/useReviewLimit";
import { REVIEW_LIMIT_REACHED } from "@/games/useReview";
import { reviewFailureMessage } from "@/lib/apiMessages";
import { isReviewing, type GameDetail } from "@/lib/endpoints";
import { reviewWords } from "@/lib/vocab";
import { cn } from "@/lib/utils";
import { panel } from "./styles";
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
      <FormButton
        className={className}
        disabled={limit.reached}
        busy={start.isPending}
        onClick={() => start.mutate()}
      >
        {children}
      </FormButton>
      <LimitLine reached={limit.reached} />
      {start.error && start.error.code !== REVIEW_LIMIT_REACHED && (
        <FailureNotice error={start.error} />
      )}
    </>
  );
}

export function ReviewStatus({ game }: { game: GameDetail }) {
  const failed = game.analysis_status === "failed";

  if (isReviewing(game)) {
    return (
      <p className={panel}>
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
