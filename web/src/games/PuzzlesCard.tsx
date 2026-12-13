import { Link } from "@tanstack/react-router";
import { lazy, Suspense } from "react";
import { Card } from "@/components/Card";
import { sectionTitle } from "@/components/printStyles";
import { ArrowGlyph, Button } from "@/components/ui/button";

const PuzzleCounts = lazy(() => import("./PuzzleCounts"));

export function PuzzlesCard() {
  return (
    <Card as="section" aria-labelledby="puzzles-heading" className="grid gap-3">
      <h2 id="puzzles-heading" className={sectionTitle}>
        Puzzles from your games
      </h2>
      <Suspense fallback={null}>
        <PuzzleCounts />
      </Suspense>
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
