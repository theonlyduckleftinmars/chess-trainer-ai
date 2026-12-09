import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { isRunning, latestSyncQuery, type Account } from "@/lib/endpoints";
import { useBeginImport } from "@/lib/useBeginImport";
import { useEnded } from "@/lib/useEnded";
import { AccountLines } from "./AccountLines";
import { GameList } from "./GameList";
import { GoalLine } from "./GoalLine";
import { syncAnnouncement } from "./syncText";
import { useGameList } from "./useGameList";

const utcDay = () => new Date().toISOString().slice(0, 10);

export function LinkedGames({ accounts }: { accounts: Account[] }) {
  const latest = useQuery(latestSyncQuery);
  const begin = useBeginImport();
  const [limitDay, setLimitDay] = useState<string>();
  const syncEnded = useEnded(isRunning(latest.data));
  const list = useGameList(syncEnded);
  const reviewsEnded = useEnded(list.reviewing);

  return (
    <>
      <AccountLines
        accounts={accounts}
        sync={latest.data}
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
      <GameList
        list={list}
        paused={limitDay === utcDay()}
        onLimitReached={() => setLimitDay(utcDay())}
      />
      <p role="status" className="sr-only">
        {syncAnnouncement(latest.data, syncEnded)}
      </p>
      <p role="status" className="sr-only">
        {list.reviewing
          ? "Reviewing your games."
          : reviewsEnded > 0
            ? "Reviews finished."
            : ""}
      </p>
    </>
  );
}
