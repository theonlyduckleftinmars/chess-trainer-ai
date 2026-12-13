import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Card } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { sectionTitle } from "@/components/printStyles";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { puzzlesQuery } from "@/lib/puzzles";

const NO_FILTER = {};
const FIRST_BATCH = 0;

export function PuzzlesCard() {
  const batch = useQuery(puzzlesQuery(NO_FILTER, FIRST_BATCH)).data;

  return (
    <Card as="section" aria-labelledby="puzzles-heading" className="grid gap-3">
      <h2 id="puzzles-heading" className={sectionTitle}>
        Puzzles from your games
      </h2>
      {batch && batch.games > 0 && (
        <>
          <p className="text-title font-normal tracking-[-0.035em] lg:text-[1.75rem] lg:leading-[1.2]">
            <Mono>{batch.due}</Mono> to repeat, <Mono>{batch.new}</Mono> new
          </p>
          <p className="text-small text-muted">
            {batch.games === 1
              ? "From your newest reviewed game."
              : `From your ${batch.games} newest reviewed games.`}{" "}
            Missed ones come back sooner.
          </p>
        </>
      )}
      <div>
        <Button asChild variant="secondary">
          <Link to="/puzzles">
            Start puzzles
            <ArrowGlyph />
          </Link>
        </Button>
      </div>
    </Card>
  );
}
