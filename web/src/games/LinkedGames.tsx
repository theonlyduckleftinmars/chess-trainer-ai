import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import {
  accountsQuery,
  isRunning,
  latestSyncQuery,
  type Account,
} from "@/lib/endpoints";
import type { GameFilter } from "@/lib/gameFilter";
import type { BeginImport } from "@/lib/useBeginImport";
import { useEnded } from "@/lib/useEnded";
import { AccountLines } from "./AccountLines";
import { GameList } from "./GameList";
import { GoalLine } from "./GoalLine";
import { NextStep } from "./NextStep";
import { syncAnnouncement } from "./syncText";
import { useArrivals } from "./useArrivals";
import { useGameList } from "./useGameList";
import { useReviewLimit } from "./useReviewLimit";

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

  useEffect(() => {
    if (syncEnded === 0) return;
    void queryClient.invalidateQueries({ queryKey: accountsQuery.queryKey });
  }, [syncEnded, queryClient]);

  return (
    <>
      <AccountLines
        accounts={accounts}
        sync={latest.data}
        syncPending={latest.isPending}
        busy={latest.isPending || isRunning(latest.data) || begin.isPending}
        begin={begin}
        reviewing={list.reviewing}
      />
      {latest.isError && (
        <FailureNotice
          error={latest.error}
          onRetry={() => void latest.refetch()}
        />
      )}
      <GoalLine />
      <NextStep
        list={list}
        filter={filter}
        page={page}
        paused={limit.reached}
        reviewsEnded={reviewsEnded}
      />
      <GameList
        list={list}
        filter={filter}
        paused={limit.reached}
        onLimitReached={limit.reach}
        syncPending={latest.isPending}
      />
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
    </>
  );
}
