import { Link } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { ArrowGlyph, Button } from "@/components/ui/button";

export function DonePage() {
  return (
    <div className="grid justify-items-start gap-3">
      <PageHeading className="mb-0">Session done</PageHeading>
      <p>What moved up will show here in the next update.</p>
      <Button asChild variant="secondary" className="-ml-2">
        <Link to="/board-vision">
          Back to Board vision
          <ArrowGlyph />
        </Link>
      </Button>
    </div>
  );
}
