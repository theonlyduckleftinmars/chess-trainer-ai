import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { PageHeading } from "@/components/PageHeading";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { EndView } from "./EndView";
import { ProgressGate } from "./ProgressGate";
import { RESULT_KEY, type SessionResult } from "./session/result";

export function DonePage() {
  const { data: result } = useQuery<SessionResult | null>({
    queryKey: RESULT_KEY,
    queryFn: () => null,
    enabled: false,
    staleTime: Infinity,
    gcTime: Infinity,
  });

  if (result) {
    return (
      <ProgressGate>
        <EndView result={result} />
      </ProgressGate>
    );
  }
  return (
    <div className="grid justify-items-start gap-3">
      <PageHeading className="mb-0">Session done</PageHeading>
      <p>
        There is no finished session to show here. Start one from Board vision.
      </p>
      <Button asChild>
        <Link to="/board-vision">
          Back to Board vision
          <ArrowGlyph />
        </Link>
      </Button>
    </div>
  );
}
