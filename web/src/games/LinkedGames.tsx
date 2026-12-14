import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import {
  accountsQuery,
  goalsQuery,
  isRunning,
  latestSyncQuery,
  type Account,
} from "@/lib/endpoints";
import type { GameFilter } from "@/lib/gameFilter";
import { RATINGS_LAND_MS } from "@/lib/polling";
import type { BeginImport } from "@/lib/useBeginImport";
import { useEnded } from "@/lib/useEnded";
import { cn } from "@/lib/utils";
import { AccountLines } from "./AccountLines";
import { hasFilter } from "./FilterLine";
import { GameList } from "./GameList";
import { GoalsCard } from "./GoalsCard";
import { NextCard, nextGame } from "./NextCard";
import { PuzzlesCard } from "./PuzzlesCard";
import { syncAnnouncement } from "./syncText";
import { useArrivals } from "./useArrivals";
import { useGameList } from "./useGameList";
import { useReviewLimit } from "./useReviewLimit";
import { useWide } from "./useWide";

export function LinkedGames({
  accounts,
  begin,
  filter,
  page,
}: {
  accounts: Account[];
  begin: BeginImport;
  filter: GameFilter;
  page: number;
}) {
  const queryClient = useQueryClient();
  const latest = useQuery(latestSyncQuery);
  const limit = useReviewLimit();
  const syncEnded = useEnded(isRunning(latest.data));
  const list = useGameList(useArrivals(latest.data), filter, page);
  const reviewsEnded = useEnded(list.reviewing > 0);
  const wide = useWide();
  const sideShown = wide || !list.pending;
  const next =
    page === 1 && !hasFilter(filter)
      ? nextGame(list.rows.map(({ game }) => game))
      : undefined;

  useEffect(() => {
    if (syncEnded === 0) return;
    void queryClient.invalidateQueries({ queryKey: accountsQuery.queryKey });
    const refreshGoals = () =>
      void queryClient.invalidateQueries({ queryKey: goalsQuery.queryKey });
    refreshGoals();
    const later = setTimeout(refreshGoals, RATINGS_LAND_MS);
    return () => clearTimeout(later);
  }, [syncEnded, queryClient]);

  return (
    <div className="grid items-start gap-6 lg:grid-cols-12">
      <div className="grid gap-6 lg:col-span-7">
        {next && <NextCard game={next} />}
        <GameList
          list={list}
          filter={filter}
          paused={limit.reached}
          onLimitReached={limit.reach}
          syncPending={latest.isPending}
        />
      </div>
      <aside
        aria-label="Goals, accounts and puzzles"
        className={cn(
          "grid gap-6 min-[58rem]:max-lg:grid-cols-3 min-[58rem]:max-lg:items-start lg:col-span-5",
          !sideShown && "max-lg:hidden",
        )}
      >
        <GoalsCard />
        <div className="grid gap-6">
          <AccountLines
            accounts={accounts}
            sync={latest.data}
            syncPending={latest.isPending}
            busy={latest.isPending || isRunning(latest.data) || begin.isPending}
            begin={begin}
            reviewing={list.reviewing}
            focusReady={sideShown}
          />
          {latest.isError && (
            <FailureNotice
              error={latest.error}
              onRetry={() => void latest.refetch()}
            />
          )}
        </div>
        <PuzzlesCard />
      </aside>
      <p role="status" className="sr-only">
        {syncAnnouncement(latest.data, syncEnded)}
      </p>
      <p role="status" className="sr-only">
        {list.reviewing > 0
          ? "Reviewing your games."
          : reviewsEnded > 0
            ? "Reviews finished."
            : ""}
      </p>
    </div>
  );
}
