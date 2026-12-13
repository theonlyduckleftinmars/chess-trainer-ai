import { Link } from "@tanstack/react-router";
import { useId } from "react";
import { Card } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { sectionTitle } from "@/components/printStyles";
import { ArrowGlyph, Button } from "@/components/ui/button";
import type { Goal } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { siteNames, timeClassLabel } from "@/lib/vocab";

const LONG_NAME = 18;
const ROW = {
  short:
    "h-16 @min-[17.5rem]/goals:h-11 @min-[17.5rem]/goals:flex-row @min-[17.5rem]/goals:items-baseline @min-[17.5rem]/goals:justify-between @min-[17.5rem]/goals:gap-x-4",
  long: "h-16 @min-[21rem]/goals:h-11 @min-[21rem]/goals:flex-row @min-[21rem]/goals:items-baseline @min-[21rem]/goals:justify-between @min-[21rem]/goals:gap-x-4",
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

export function GoalList({
  goals,
  labelledBy,
}: {
  goals: readonly Goal[];
  labelledBy: string;
}) {
  return (
    <ul aria-labelledby={labelledBy} className="@container/goals grid">
      {goals.map((goal) => (
        <GoalItem key={`${goal.site}-${goal.time_class}`} goal={goal} />
      ))}
    </ul>
  );
}

export function Goals({ goals }: { goals: readonly Goal[] }) {
  const labelId = useId();
  const none = goals.length === 0;
  return (
    <Card className="grid gap-3">
      <div className="flex h-11 items-center justify-between gap-x-4">
        {none ? (
          <p>No goal set.</p>
        ) : (
          <p className={sectionTitle}>
            <span id={labelId}>{goals.length === 1 ? "Goal" : "Goals"}</span>
            <span className="sr-only">:</span>
          </p>
        )}
        <Button asChild variant="secondary" size="sm">
          <Link
            to="/settings"
            aria-label={none ? undefined : "Change your goals"}
          >
            {none ? "Set a goal" : "Change"}
            <ArrowGlyph />
          </Link>
        </Button>
      </div>
      {!none && <GoalList goals={goals} labelledBy={labelId} />}
    </Card>
  );
}
