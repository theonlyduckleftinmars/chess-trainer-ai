import { Link, useParams } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { stepOf } from "./mastery";
import { isSquareSession } from "./session/queues";
import { SquareSession } from "./session/SquareSession";

function PlayComingSoon() {
  const step = stepOf("play");
  return (
    <div className="grid justify-items-start gap-3">
      <PageHeading className="mb-0">{`${step.title}, openings`}</PageHeading>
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

export function SessionPage() {
  const { step } = useParams({ from: "/signed-in/board-vision/session/$step" });
  return isSquareSession(step) ? (
    <SquareSession key={step} session={step} />
  ) : (
    <PlayComingSoon />
  );
}
