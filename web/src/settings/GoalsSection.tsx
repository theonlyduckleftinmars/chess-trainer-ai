import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { GoalForm } from "@/components/GoalForm";
import { FormButton } from "@/components/FormButton";
import { sectionHead, sectionTitle } from "@/components/printStyles";
import {
  goalsQuery,
  removeGoal,
  saveGoal,
  type Goal,
  type SyncedGoal,
} from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";
import { cn } from "@/lib/utils";
import { siteNames, timeClassLabel } from "@/lib/vocab";

const blank = { site: "chesscom", time_class: "rapid" } as const;

function name(goal: Goal) {
  return `${siteNames[goal.site]} ${timeClassLabel(goal.site, goal.time_class)}`;
}

function savedLine(saved: SyncedGoal, sent: Goal) {
  const line = `Saved the ${name(saved)} goal: ${saved.current_rating} to ${saved.goal_rating}.`;
  return saved.rating_synced_at && saved.current_rating !== sent.current_rating
    ? `${line} Your ${siteNames[saved.site]} rating is synced, so we used ${saved.current_rating} instead of ${sent.current_rating}.`
    : line;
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
    content = (
      <p role="status" className="min-h-24 text-muted-foreground sm:min-h-40">
        Loading...
      </p>
    );
  } else if (goals.isError) {
    content = (
      <FailureNotice error={goals.error} onRetry={() => void goals.refetch()} />
    );
  } else if (goals.data.length === 0) {
    content = (
      <p className="text-muted-foreground">No goals yet. Add one below.</p>
    );
  } else {
    content = (
      <ul>
        {goals.data.map((goal) => (
          <li
            key={`${goal.site}-${goal.time_class}`}
            className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b py-2 first:border-t"
          >
            <p>
              {name(goal)}: {goal.current_rating} to {goal.goal_rating}
            </p>
            <div className="flex gap-3">
              <FormButton
                variant="outline"
                aria-label={`Change ${name(goal)} goal`}
                onClick={() => {
                  save.reset();
                  setEditing(goal);
                }}
              >
                Change
              </FormButton>
              <FormButton
                variant="outline"
                aria-label={`Remove ${name(goal)} goal`}
                disabled={remove.isPending}
                onClick={() => remove.mutate(goal)}
              >
                Remove
              </FormButton>
            </div>
          </li>
        ))}
      </ul>
    );
  }

  return (
    <section aria-labelledby="goals-heading" className={sectionHead}>
      <h2
        id="goals-heading"
        ref={heading}
        tabIndex={-1}
        className={cn(sectionTitle, "mb-4 outline-none")}
      >
        Goals
      </h2>
      {content}
      {remove.error && <FailureNotice error={remove.error} />}
      <p role="status" className="mt-4 text-sm">
        {save.isSuccess && savedLine(save.data, save.variables)}
      </p>
      <h3 className="mt-8 mb-4 text-lg leading-[1.3] font-semibold">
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
        synced={goals.data}
        onSave={(goal) => save.mutate(goal)}
      />
    </section>
  );
}
