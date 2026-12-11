import { fieldLabel } from "@/components/printStyles";
import { ago } from "@/games/describe";
import type { SyncedGoal } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { siteNames, type Site, type TimeClass } from "@/lib/vocab";

export type Synced = { rating: number; at: string };

export function syncedRatingOf(
  goals: readonly SyncedGoal[] | undefined,
  site: Site,
  timeClass: TimeClass,
): Synced | undefined {
  for (const goal of goals ?? []) {
    if (
      goal.site === site &&
      goal.time_class === timeClass &&
      goal.rating_synced_at
    ) {
      return { rating: goal.current_rating, at: goal.rating_synced_at };
    }
  }
}

export function SyncedRating({ site, synced }: { site: Site; synced: Synced }) {
  return (
    <div className="grid gap-2">
      <p className={cn("text-sm", fieldLabel)}>Rating now</p>
      <p className="flex min-h-11 items-center">
        {synced.rating} on {siteNames[site]}, updated {ago(synced.at)}
      </p>
    </div>
  );
}
