import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Card } from "@/components/Card";
import { FailureNotice } from "@/components/FailureNotice";
import { Mono } from "@/components/Mono";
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

const headingClass =
  "text-title font-normal tracking-[-0.035em] lg:text-[1.75rem] lg:leading-[1.2]";
const cardClass = "overflow-hidden p-0";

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
  const goals = useQuery({ ...goalsQuery, refetchOnMount: false });
  return waiting || goals.isPending ? null : <RowsSkeleton />;
}

function ListHead({ total }: { total: number }) {
  return (
    <div className="flex items-baseline justify-between gap-x-4">
      <h2 className={headingClass}>All games</h2>
      {total > 0 && (
        <p className="text-small text-muted">
          <Mono>{total}</Mono> {total === 1 ? "game" : "games"}, newest first
        </p>
      )}
    </div>
  );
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
      <div className="grid gap-3">
        <ListHead total={0} />
        <Card className={cardClass}>
          <p role="status" className="px-4 py-4 text-muted sm:px-6">
            Loading your games...
          </p>
          <StandIn waiting={syncPending} />
        </Card>
      </div>
    );
  }
  const { failure } = list;
  if (failure && !list.loaded) {
    return <FailureNotice error={failure.error} onRetry={failure.retry} />;
  }

  const pastTheEnd = list.rows.length === 0 && list.page > 1 && list.total > 0;
  const empty = list.rows.length === 0;

  return (
    <div className="grid gap-3">
      <ListHead total={list.total} />
      <LimitLine reached={paused} />
      {hasFilter(filter) && (
        <FilterLine
          filter={filter}
          openingName={list.rows[0]?.game.opening?.name}
          empty={empty && !pastTheEnd}
        />
      )}
      {failure && (
        <FailureNotice error={failure.error} onRetry={failure.retry} />
      )}
      {pastTheEnd ? (
        <PastTheEnd list={list} />
      ) : (
        !(empty && hasFilter(filter)) && (
          <Card as="section" aria-label="Games" className={cardClass}>
            {empty ? (
              <p className="px-4 py-4 sm:px-6">No games yet.</p>
            ) : (
              <ul className="@container/rows [&>li:last-child]:border-b-0">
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
            {!empty && list.lastPage > 1 && <GamePager list={list} />}
          </Card>
        )
      )}
      <p role="status" className="sr-only">
        {list.changing ? `Loading page ${list.page}...` : ""}
      </p>
    </div>
  );
}
