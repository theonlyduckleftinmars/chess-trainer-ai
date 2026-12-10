import { StartReview } from "./ReviewStatus";

export function ReviewAgain({ gameId }: { gameId: string }) {
  return (
    <div className="grid justify-items-start gap-3 rounded-[3px] border border-spot/35 bg-accent px-4 py-3">
      <p>
        Review this game again to add what players near your goal would play.
      </p>
      <StartReview gameId={gameId} className="focus-visible:ring-offset-accent">
        Review again
      </StartReview>
    </div>
  );
}
