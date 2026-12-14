import { Link } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { checkLine } from "./MasteredCard";
import {
  allMastered,
  stepBefore,
  type Progress,
  type SessionId,
} from "./mastery";
import { headingOf } from "./session/result";

function reason(id: SessionId, progress: Progress, today: number) {
  if (id === "check" && allMastered(progress)) {
    return checkLine(progress.checkAt - today);
  }
  const { number, step } = stepBefore(id);
  const sub = step.id === "play" ? "openings" : step.sub;
  return `This step opens after step ${number}: ${step.title}, ${sub}.`;
}

export function LockedStep({
  id,
  progress,
  today,
}: {
  id: SessionId;
  progress: Progress;
  today: number;
}) {
  return (
    <div className="grid justify-items-start gap-3">
      <PageHeading className="mb-0">{headingOf(id)}</PageHeading>
      <p>{reason(id, progress, today)}</p>
      <Button asChild>
        <Link to="/board-vision">
          Back to Board vision
          <ArrowGlyph />
        </Link>
      </Button>
    </div>
  );
}
