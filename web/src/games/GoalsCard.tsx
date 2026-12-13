import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useId } from "react";
import { Card } from "@/components/Card";
import { FailureNotice } from "@/components/FailureNotice";
import { Mono } from "@/components/Mono";
import { sectionTitle } from "@/components/printStyles";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { goalsQuery, type Goal } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { siteNames, timeClassLabel } from "@/lib/vocab";

const LONG_NAME = 18;
const ROW = {
  short:
    "h-16 sm:max-lg:h-auto sm:max-lg:min-h-16 @min-[17.5rem]/goals:h-11 @min-[17.5rem]/goals:flex-row @min-[17.5rem]/goals:items-baseline @min-[17.5rem]/goals:justify-between @min-[17.5rem]/goals:gap-x-4",
  long: "h-16 sm:max-lg:h-auto sm:max-lg:min-h-16 @min-[21rem]/goals:h-11 @min-[21rem]/goals:flex-row @min-[21rem]/goals:items-baseline @min-[21rem]/goals:justify-between @min-[21rem]/goals:gap-x-4",
};

const goalName = (goal: Goal) =>
  `${siteNames[goal.site]} ${timeClassLabel(goal.site, goal.time_class)}`;

function GoalItem({ goal }: { goal: Goal }) {
  const name = goalName(goal);
  return (
    <li
      className={cn(
        "flex flex-col justify-center border-b border-line py-2 leading-6 last:border-b-0",
        name.length > LONG_NAME ? ROW.long : ROW.short,
      )}
    >
      <span>{name}</span>{" "}
      <Mono className="whitespace-nowrap">
        <span className="sr-only">
          {`${goal.current_rating} to ${goal.goal_rating}`}
        </span>
        <span aria-hidden="true">
          <span className="text-small text-muted">
            {goal.current_rating} →{" "}
          </span>
          <b className="text-card-title font-medium">{goal.goal_rating}</b>
        </span>
      </Mono>
    </li>
  );
}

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
        <ul aria-labelledby={headingId} className="@container/goals grid">
          {goals.data.map((goal) => (
            <GoalItem key={`${goal.site}-${goal.time_class}`} goal={goal} />
          ))}
        </ul>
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
