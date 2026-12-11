import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { SelectField } from "@/components/SelectField";
import { TextField } from "@/auth/TextField";
import type { ApiError } from "@/lib/api";
import { SyncedRating, syncedRatingOf } from "@/components/SyncedRating";
import type { Game, Goal, SyncedGoal } from "@/lib/endpoints";
import { mostPlayedTimeClass, newestRating } from "@/lib/startingGoal";
import {
  MAX_RATING,
  MIN_RATING,
  siteNames,
  sites,
  timeClassLabel,
  timeClasses,
  type Site,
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
const timeOptions = (site: Site) =>
  timeClasses.map((value) => ({ value, label: timeClassLabel(site, value) }));

export function GoalForm({
  defaults,
  submitLabel,
  pendingLabel,
  pending,
  error,
  autoFocus = false,
  games,
  synced: syncedGoals,
  onSave,
}: {
  defaults: Pick<Goal, "site" | "time_class"> & Partial<Goal>;
  submitLabel: string;
  pendingLabel: string;
  pending: boolean;
  error: ApiError | null;
  autoFocus?: boolean;
  games?: readonly Game[];
  synced?: readonly SyncedGoal[];
  onSave: (goal: Goal) => void;
}) {
  const {
    register,
    handleSubmit,
    setValue,
    resetField,
    watch,
    formState: { errors },
  } = useForm<Goal>({ resolver: zodResolver(schema), defaultValues: defaults });
  const [timeClassIsTheirs, setTimeClassIsTheirs] = useState(false);
  const [ratingIsTheirs, setRatingIsTheirs] = useState(false);
  const site = watch("site");
  const timeClass = watch("time_class");
  const synced = syncedRatingOf(syncedGoals, site, timeClass);
  const syncedRating = synced?.rating;

  useEffect(() => {
    if (syncedRating === undefined) resetField("current_rating");
    else setValue("current_rating", syncedRating);
  }, [syncedRating, setValue, resetField]);

  useEffect(() => {
    if (!games || timeClassIsTheirs) return;
    setValue(
      "time_class",
      mostPlayedTimeClass(games, site) ?? defaults.time_class,
    );
  }, [games, site, timeClassIsTheirs, setValue, defaults.time_class]);

  useEffect(() => {
    if (!games || ratingIsTheirs || syncedRating !== undefined) return;
    const rating = newestRating(games, site, timeClass);
    if (rating === undefined) resetField("current_rating");
    else setValue("current_rating", rating);
  }, [
    games,
    site,
    timeClass,
    ratingIsTheirs,
    syncedRating,
    setValue,
    resetField,
  ]);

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
          options={timeOptions(site)}
          {...register("time_class", {
            onChange: () => setTimeClassIsTheirs(true),
            onBlur: () => setTimeClassIsTheirs(true),
          })}
        />
        {synced ? (
          <SyncedRating site={site} synced={synced} />
        ) : (
          <TextField
            label="Rating now"
            type="number"
            inputMode="numeric"
            error={errors.current_rating?.message}
            {...register("current_rating", {
              valueAsNumber: true,
              onChange: () => setRatingIsTheirs(true),
            })}
          />
        )}
        <TextField
          label="Goal rating"
          type="number"
          inputMode="numeric"
          error={errors.goal_rating?.message}
          {...register("goal_rating", { valueAsNumber: true })}
        />
      </div>
      {error && <FailureNotice error={error} />}
      <FormButton
        type="submit"
        busy={pending}
        busyLabel={pendingLabel}
        className="justify-self-start"
      >
        {submitLabel}
      </FormButton>
    </form>
  );
}
