import { useParams } from "@tanstack/react-router";
import { PlaySession } from "./play/PlaySession";
import { isSquareSession } from "./session/queues";
import { SquareSession } from "./session/SquareSession";

export function SessionPage() {
  const { step } = useParams({ from: "/signed-in/board-vision/session/$step" });
  return isSquareSession(step) ? (
    <SquareSession key={step} session={step} />
  ) : (
    <PlaySession />
  );
}
