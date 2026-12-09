import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { GoalForm } from "@/components/GoalForm";
import { Button } from "@/components/ui/button";
import { goalsQuery, removeGoal, saveGoal, type Goal } from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";
import { siteNames, timeClassLabel } from "@/lib/vocab";

const blank = { site: "chesscom", time_class: "rapid" } as const;

function name(goal: Goal) {
  return `${siteNames[goal.site]} ${timeClassLabel(goal.site, goal.time_class)}`;
}

export function GoalsSection() {
  const queryClient = useQueryClient();
  const goals = useQuery(goalsQuery);
  const [editing, setEditing] = useState<Goal>();
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: goalsQuery.queryKey });

  const [formKey, setFormKey] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (formKey > 0 && document.activeElement === document.body) {
      heading.current?.focus();
    }
  }, [formKey]);

  const save = useUserMutation({
    mutationFn: saveGoal,
    onSuccess: () => {
      setEditing(undefined);
      setFormKey((key) => key + 1);
    },
    onSettled: refresh,
  });
  const remove = useUserMutation({
    mutationFn: (goal: Goal, owner) =>
      removeGoal(goal.site, goal.time_class, owner),
    onSettled: refresh,
  });

  let content;
  if (goals.isPending) {
    content = <p role="status">Loading...</p>;
  } else if (goals.isError) {
    content = (
      <FailureNotice error={goals.error} onRetry={() => void goals.refetch()} />
    );
  } else if (goals.data.length === 0) {
    content = <p>No goals yet. Add one below.</p>;
  } else {
    content = (
      <ul className="grid gap-2">
        {goals.data.map((goal) => (
          <li
            key={`${goal.site}-${goal.time_class}`}
            className="flex items-center justify-between gap-4"
          >
            <p>
              {name(goal)}: {goal.current_rating} to {goal.goal_rating}
            </p>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                aria-label={`Change ${name(goal)} goal`}
                onClick={() => {
                  save.reset();
                  setEditing(goal);
                }}
              >
                Change
              </Button>
              <Button
                variant="outline"
                size="sm"
                aria-label={`Remove ${name(goal)} goal`}
                disabled={remove.isPending}
                onClick={() => remove.mutate(goal)}
              >
                Remove
              </Button>
            </div>
          </li>
        ))}
      </ul>
    );
  }

  return (
    <section aria-labelledby="goals-heading">
      <h2
        id="goals-heading"
        ref={heading}
        tabIndex={-1}
        className="mb-4 text-lg font-semibold outline-none"
      >
        Goals
      </h2>
      {content}
      {remove.error && <FailureNotice error={remove.error} />}
      <p role="status" className="mt-4 text-sm">
        {save.isSuccess &&
          `Saved the ${name(save.data)} goal: ${save.data.current_rating} to ${save.data.goal_rating}.`}
      </p>
      <h3 className="mt-6 mb-4 font-medium">
        {editing ? `Change the ${name(editing)} goal` : "Add a goal"}
      </h3>
      <GoalForm
        key={`${editing ? name(editing) : "new"}-${formKey}`}
        defaults={editing ?? blank}
        submitLabel="Save goal"
        pendingLabel="Saving..."
        pending={save.isPending}
        error={save.error}
        autoFocus={editing !== undefined}
        onSave={(goal) => save.mutate(goal)}
      />
    </section>
  );
}
