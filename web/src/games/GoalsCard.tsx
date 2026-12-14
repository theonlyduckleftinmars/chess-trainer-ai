import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useId } from "react";
import { Card } from "@/components/Card";
import { FailureNotice } from "@/components/FailureNotice";
import { sectionTitle } from "@/components/printStyles";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { goalsQuery } from "@/lib/endpoints";
import { GoalList } from "./GoalLine";

export function GoalsCard() {
  const goals = useQuery(goalsQuery);
  const headingId = useId();
  const none = goals.data?.length === 0;

  return (
    <Card as="section" aria-labelledby={headingId} className="grid gap-3">
      <div className="flex h-11 items-center justify-between gap-x-4">
        <h2 id={headingId} className={sectionTitle}>
          Review goals
        </h2>
        {goals.data && !none && (
          <Button asChild variant="secondary" size="sm">
            <Link to="/settings" aria-label="Change your goals">
              Change
              <ArrowGlyph />
            </Link>
          </Button>
        )}
      </div>
      {goals.isPending && <p className="text-muted">Loading...</p>}
      {none && (
        <>
          <p className="leading-6">No goal set.</p>
          <div>
            <Button asChild variant="secondary" size="sm">
              <Link to="/settings">
                Set a goal
                <ArrowGlyph />
              </Link>
            </Button>
          </div>
        </>
      )}
      {goals.data && goals.data.length > 0 && (
        <GoalList goals={goals.data} labelledBy={headingId} />
      )}
      {goals.isError && (
        <FailureNotice
          error={goals.error}
          onRetry={() => void goals.refetch()}
        />
      )}
    </Card>
  );
}
