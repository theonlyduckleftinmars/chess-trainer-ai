import { Link } from "@tanstack/react-router";
import { Card } from "@/components/Card";
import { sectionTitle } from "@/components/printStyles";
import { ArrowGlyph, Button } from "@/components/ui/button";

export function PuzzlesCard() {
  return (
    <Card as="section" aria-labelledby="puzzles-heading" className="grid gap-3">
      <h2 id="puzzles-heading" className={sectionTitle}>
        Puzzles from your games
      </h2>
      <p className="text-small text-muted">
        From your newest reviewed games. Missed ones come back sooner.
      </p>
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
