import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Fragment, type ReactNode } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { rowLink } from "@/components/printStyles";
import { goalsQuery, type Goal } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { siteNames, timeClassLabel } from "@/lib/vocab";

export function Strip({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-[4.4375rem] flex-wrap items-center gap-x-4 gap-y-1 border-t-3 border-spot bg-paper px-4 py-3">
      {children}
    </div>
  );
}

export function Goals({ goals }: { goals: Goal[] }) {
  if (goals.length === 0) {
    return (
      <p>
        No goal set.{" "}
        <Link to="/settings" className={rowLink}>
          Set a goal
        </Link>
      </p>
    );
  }
  return (
    <>
      <p className="font-semibold">
        <span className="mr-1.5 text-lg font-extrabold tracking-[0.04em] text-spot uppercase font-stretch-[68%]">
          {goals.length === 1 ? "Goal" : "Goals"}
          <span className="sr-only">:</span>
        </span>{" "}
        {goals.map((goal, index) => (
          <Fragment key={`${goal.site}-${goal.time_class}`}>
            {index > 0 && "; "}
            {`${siteNames[goal.site]} ${timeClassLabel(goal.site, goal.time_class)} `}
            <span className="font-bold">{goal.current_rating}</span>
            {" to "}
            <span className="text-[1.75rem] leading-none font-extrabold text-spot font-stretch-[68%]">
              {goal.goal_rating}
            </span>
          </Fragment>
        ))}
      </p>
      <Link
        to="/settings"
        className={cn(rowLink, "ml-auto")}
        aria-label="Change your goals"
      >
        Change
      </Link>
    </>
  );
}

export function GoalLine() {
  const goals = useQuery(goalsQuery);

  if (goals.isPending) {
    return (
      <Strip>
        <p className="text-muted-foreground">Loading...</p>
      </Strip>
    );
  }
  const failure = goals.isError && (
    <FailureNotice error={goals.error} onRetry={() => void goals.refetch()} />
  );
  if (goals.data === undefined) return failure;
  return (
    <>
      <Strip>
        <Goals goals={goals.data} />
      </Strip>
      {failure}
    </>
  );
}
