import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { EmptyState } from "@/components/EmptyState";
import { FailureNotice } from "@/components/FailureNotice";
import { notice } from "@/components/printStyles";
import { RowsSkeleton } from "@/components/Skeletons";
import { goalsQuery } from "@/lib/endpoints";
import type { GameFilter } from "@/lib/gameFilter";
import { textLink } from "@/lib/utils";
import { FilterLine, hasFilter } from "./FilterLine";
import { GamePager, pageLink } from "./GamePager";
import { GameRow } from "./GameRow";
import { LimitLine } from "./LimitLine";
import type { GameList as List } from "./useGameList";

function PastTheEnd({ list }: { list: List }) {
  const last = Math.max(1, Math.min(list.pages, list.page - 1));
  return (
    <p className={notice}>
      There&apos;s no page {list.page}.{" "}
      <Link
        {...pageLink(last, list.focusOnArrival)}
        activeOptions={{ exact: true }}
        className={textLink}
      >
        Go to page {last}
      </Link>
      .
    </p>
  );
}

function StandIn({ waiting }: { waiting: boolean }) {
  const goals = useQuery(goalsQuery);
  return waiting || goals.isPending ? null : <RowsSkeleton />;
}

export function GameList({
  list,
  filter,
  paused,
  onLimitReached,
  syncPending,
}: {
  list: List;
  filter: GameFilter;
  paused: boolean;
  onLimitReached: () => void;
  syncPending: boolean;
}) {
  if (list.pending) {
    return (
      <>
        <p role="status" className="py-3 text-muted-foreground">
          Loading your games...
        </p>
        <StandIn waiting={syncPending} />
      </>
    );
  }
  const { failure } = list;
  if (failure && !list.loaded) {
    return <FailureNotice error={failure.error} onRetry={failure.retry} />;
  }

  const pastTheEnd = list.rows.length === 0 && list.page > 1 && list.total > 0;

  return (
    <section aria-label="Games" className="grid gap-4">
      <LimitLine reached={paused} />
      {hasFilter(filter) && (
        <FilterLine
          filter={filter}
          openingName={list.rows[0]?.game.opening?.name}
          empty={list.rows.length === 0 && !pastTheEnd}
        />
      )}
      {pastTheEnd ? (
        <PastTheEnd list={list} />
      ) : list.rows.length === 0 ? (
        !hasFilter(filter) && (
          <EmptyState title="No games yet">
            <p className="text-muted-foreground">
              Your rated games show up here after your first sync finishes.
            </p>
          </EmptyState>
        )
      ) : (
        <ul className="border-t-2 border-foreground">
          {list.rows.map(({ game, autoFocus }) => (
            <GameRow
              key={game.id}
              game={game}
              paused={paused}
              autoFocus={autoFocus}
              onLimitReached={onLimitReached}
            />
          ))}
        </ul>
      )}
      {failure && (
        <FailureNotice error={failure.error} onRetry={failure.retry} />
      )}
      {list.rows.length > 0 && list.lastPage > 1 && <GamePager list={list} />}
      <p role="status" className="sr-only">
        {list.changing ? `Loading page ${list.page}...` : ""}
      </p>
    </section>
  );
}
