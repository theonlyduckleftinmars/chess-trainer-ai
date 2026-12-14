import { TrainHeader } from "@/components/TrainHeader";
import { BoardVisionHub } from "./BoardVisionHub";
import { ProgressGate } from "./ProgressGate";
import { SaveStatus } from "./SaveStatus";
import { useBoardVisionProgress } from "./useBoardVisionProgress";

function Hub() {
  const { progress, today } = useBoardVisionProgress();
  return (
    <>
      <div className="mb-4 empty:hidden">
        <SaveStatus />
      </div>
      <BoardVisionHub progress={progress} today={today} />
    </>
  );
}

export function BoardVisionPage() {
  return (
    <div>
      <TrainHeader title="Board vision" />
      <ProgressGate>
        <Hub />
      </ProgressGate>
    </div>
  );
}
