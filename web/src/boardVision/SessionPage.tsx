import { useParams } from "@tanstack/react-router";
import { useState } from "react";
import { LockedStep } from "./LockedStep";
import { sessionOpen, type SessionId } from "./mastery";
import { PlaySession } from "./play/PlaySession";
import { ProgressGate } from "./ProgressGate";
import { isSquareSession } from "./session/queues";
import { SquareSession } from "./session/SquareSession";
import { useBoardVisionProgress } from "./useBoardVisionProgress";

function Gate({ step }: { step: SessionId }) {
  const { progress, today } = useBoardVisionProgress();
  const [open] = useState(() => sessionOpen(progress, step, today));
  if (!open) return <LockedStep id={step} progress={progress} today={today} />;
  return isSquareSession(step) ? (
    <SquareSession session={step} />
  ) : (
    <PlaySession />
  );
}

export function SessionPage() {
  const { step } = useParams({ from: "/signed-in/board-vision/session/$step" });
  return (
    <ProgressGate>
      <Gate key={step} step={step} />
    </ProgressGate>
  );
}
