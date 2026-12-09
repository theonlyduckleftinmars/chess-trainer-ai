import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { FailureNotice } from "@/components/FailureNotice";
import { SelectField } from "@/components/SelectField";
import { TextField } from "@/auth/TextField";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api";
import type { Goal } from "@/lib/endpoints";
import {
  MAX_RATING,
  MIN_RATING,
  siteNames,
  sites,
  timeClassNames,
  timeClasses,
} from "@/lib/vocab";

const ratingMessage = `Enter a rating from ${MIN_RATING} to ${MAX_RATING}.`;
const rating = z
  .number({ error: ratingMessage })
  .int(ratingMessage)
  .min(MIN_RATING, ratingMessage)
  .max(MAX_RATING, ratingMessage);

const schema = z.object({
  site: z.enum(sites),
  time_class: z.enum(timeClasses),
  current_rating: rating,
  goal_rating: rating,
});

const siteOptions = sites.map((value) => ({ value, label: siteNames[value] }));
const timeOptions = timeClasses.map((value) => ({
  value,
  label: timeClassNames[value],
}));

export function GoalForm({
  defaults,
  submitLabel,
  pendingLabel,
  pending,
  error,
  autoFocus = false,
  onSave,
}: {
  defaults: Pick<Goal, "site" | "time_class"> & Partial<Goal>;
  submitLabel: string;
  pendingLabel: string;
  pending: boolean;
  error: ApiError | null;
  autoFocus?: boolean;
  onSave: (goal: Goal) => void;
}) {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Goal>({ resolver: zodResolver(schema), defaultValues: defaults });

  return (
    <form onSubmit={handleSubmit(onSave)} noValidate className="grid gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField
          label="Site"
          options={siteOptions}
          autoFocus={autoFocus}
          {...register("site")}
        />
        <SelectField
          label="Time control"
          options={timeOptions}
          {...register("time_class")}
        />
        <TextField
          label="Rating now"
          type="number"
          inputMode="numeric"
          error={errors.current_rating?.message}
          {...register("current_rating", { valueAsNumber: true })}
        />
        <TextField
          label="Goal rating"
          type="number"
          inputMode="numeric"
          error={errors.goal_rating?.message}
          {...register("goal_rating", { valueAsNumber: true })}
        />
      </div>
      {error && <FailureNotice error={error} />}
      <Button type="submit" disabled={pending} className="justify-self-start">
        {pending ? pendingLabel : submitLabel}
      </Button>
    </form>
  );
}
