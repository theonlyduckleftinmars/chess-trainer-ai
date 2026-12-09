import { FailureNotice } from "@/components/FailureNotice";
import { Button } from "@/components/ui/button";
import { LimitLine } from "@/games/LimitLine";
import { useReviewLimit } from "@/games/useReviewLimit";
import { REVIEW_LIMIT_REACHED } from "@/games/useReview";
import { reviewFailureMessage } from "@/lib/apiMessages";
import { isReviewing, type GameDetail } from "@/lib/endpoints";
import { useStartReview } from "./useStartReview";

export function ReviewStatus({ game }: { game: GameDetail }) {
  const limit = useReviewLimit();
  const start = useStartReview(game.id, limit.reach);
  const failed = game.analysis_status === "failed";

  if (isReviewing(game)) {
    return <p>Reviewing... this usually takes under a minute.</p>;
  }
  return (
    <div className="grid content-start justify-items-start gap-3">
      {failed && (
        <p role="alert">
          Review failed. {reviewFailureMessage(game.analysis_error)}
        </p>
      )}
      <Button
        className="max-md:h-11"
        disabled={start.isPending || limit.reached}
        onClick={() => start.mutate()}
      >
        {failed ? "Try again" : "Review this game"}
      </Button>
      <LimitLine reached={limit.reached} />
      {start.error && start.error.code !== REVIEW_LIMIT_REACHED && (
        <FailureNotice error={start.error} />
      )}
    </div>
  );
}
