import { Link, useParams } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { stepOf, type SessionId } from "./mastery";

function titleOf(session: SessionId) {
  if (session === "check") return "2-minute check";
  if (session === "mix") return "Practice";
  const step = stepOf(session);
  return `${step.title}, ${step.id === "play" ? "openings" : step.sub}`;
}

export function SessionPage() {
  const { step } = useParams({ from: "/signed-in/board-vision/session/$step" });

  return (
    <div className="grid justify-items-start gap-3">
      <PageHeading className="mb-0">{titleOf(step)}</PageHeading>
      <p>Sessions are coming in the next update.</p>
      <Button asChild variant="secondary" className="-ml-2">
        <Link to="/board-vision">
          Back to Board vision
          <ArrowGlyph />
        </Link>
      </Button>
    </div>
  );
}
