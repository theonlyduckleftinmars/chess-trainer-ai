import { TrainHeader } from "@/components/TrainHeader";
import { BoardVisionHub } from "./BoardVisionHub";
import { useBoardVisionProgress } from "./useBoardVisionProgress";

export function BoardVisionPage() {
  const { progress, today } = useBoardVisionProgress();

  return (
    <div>
      <TrainHeader title="Board vision" />
      <p className="mb-6 max-w-[65ch] text-small text-muted">
        Saving progress is coming soon. For now, progress lasts until you close
        the page.
      </p>
      <BoardVisionHub progress={progress} today={today} />
    </div>
  );
}
