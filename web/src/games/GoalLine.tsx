import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { FailureNotice } from "@/components/FailureNotice";
import { goalsQuery } from "@/lib/endpoints";
import { textLink } from "@/lib/utils";
import { siteNames, timeClassLabel } from "@/lib/vocab";

export function GoalLine() {
  const goals = useQuery(goalsQuery);

  if (goals.isPending) return <p>Loading...</p>;
  if (goals.isError) {
    return (
      <FailureNotice error={goals.error} onRetry={() => void goals.refetch()} />
    );
  }
  if (goals.data.length === 0) {
    return (
      <p>
        No goal set.{" "}
        <Link to="/settings" className={textLink}>
          Set a goal
        </Link>
      </p>
    );
  }
  return (
    <p>
      {goals.data.length === 1 ? "Goal" : "Goals"}:{" "}
      {goals.data
        .map(
          (goal) =>
            `${siteNames[goal.site]} ${timeClassLabel(goal.site, goal.time_class)} ${goal.current_rating} to ${goal.goal_rating}`,
        )
        .join("; ")}{" "}
      <Link to="/settings" className={textLink} aria-label="Change your goals">
        Change
      </Link>
    </p>
  );
}
