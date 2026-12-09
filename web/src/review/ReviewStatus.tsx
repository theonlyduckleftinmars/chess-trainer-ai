import { FailureNotice } from "@/components/FailureNotice";
import { Button } from "@/components/ui/button";
import { reviewFailureMessage } from "@/lib/apiMessages";
import { isReviewing, type GameDetail } from "@/lib/endpoints";
import { useStartReview } from "./useStartReview";

export function ReviewStatus({ game }: { game: GameDetail }) {
  const start = useStartReview(game.id);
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
      <Button disabled={start.isPending} onClick={() => start.mutate()}>
        {failed ? "Try again" : "Review this game"}
      </Button>
      {start.error && <FailureNotice error={start.error} />}
    </div>
  );
}
