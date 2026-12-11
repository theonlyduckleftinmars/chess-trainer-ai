import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type ReactNode, useId } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { rowLink } from "@/components/printStyles";
import { goalsQuery, type Goal } from "@/lib/endpoints";
import { siteNames, timeClassLabel } from "@/lib/vocab";

export function Strip({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-[4.4375rem] flex-wrap items-center gap-x-4 gap-y-1 border-t-3 border-spot bg-paper px-4 py-3">
      {children}
    </div>
  );
}

function GoalItem({ goal }: { goal: Goal }) {
  return (
    <li className="box-content block h-13 content-center min-[30rem]:h-9">
      <span className="block whitespace-nowrap min-[30rem]:inline">
        {`${siteNames[goal.site]} ${timeClassLabel(goal.site, goal.time_class)}`}
      </span>{" "}
      <span className="block whitespace-nowrap leading-none min-[30rem]:ml-2 min-[30rem]:inline">
        <span className="font-bold">{goal.current_rating}</span>
        {" to "}
        <span className="text-[1.75rem] leading-none font-extrabold text-spot font-stretch-[68%]">
          {goal.goal_rating}
        </span>
      </span>
    </li>
  );
}

export function Goals({ goals }: { goals: Goal[] }) {
  const labelId = useId();
  const none = goals.length === 0;
  return (
    <div className="w-full min-w-0">
      <div className="flex h-11 items-center justify-between gap-x-4">
        {none ? (
          <p>No goal set.</p>
        ) : (
          <p className="text-lg font-extrabold tracking-[0.04em] text-spot uppercase font-stretch-[68%]">
            <span id={labelId}>{goals.length === 1 ? "Goal" : "Goals"}</span>
            <span className="sr-only">:</span>
          </p>
        )}
        <Link
          to="/settings"
          className={rowLink}
          aria-label={none ? undefined : "Change your goals"}
        >
          {none ? "Set a goal" : "Change"}
        </Link>
      </div>
      {!none && (
        <ul
          aria-labelledby={labelId}
          className="divide-y font-semibold min-[30rem]:divide-y-0"
        >
          {goals.map((goal) => (
            <GoalItem key={`${goal.site}-${goal.time_class}`} goal={goal} />
          ))}
        </ul>
      )}
    </div>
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
