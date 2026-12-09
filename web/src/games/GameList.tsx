import { FailureNotice } from "@/components/FailureNotice";
import { Button } from "@/components/ui/button";
import type { GameFilter } from "@/lib/gameFilter";
import { FilterLine, hasFilter } from "./FilterLine";
import { GameRow } from "./GameRow";
import { LimitLine } from "./LimitLine";
import type { GameList as List } from "./useGameList";

export function GameList({
  list,
  filter,
  paused,
  onLimitReached,
}: {
  list: List;
  filter: GameFilter;
  paused: boolean;
  onLimitReached: () => void;
}) {
  if (list.pending) {
    return <p role="status">Loading your games...</p>;
  }
  const { failure } = list;
  if (failure && !list.loaded) {
    return <FailureNotice error={failure.error} onRetry={failure.retry} />;
  }

  return (
    <section aria-label="Games" className="grid gap-3">
      <LimitLine reached={paused} />
      {hasFilter(filter) && (
        <FilterLine
          filter={filter}
          openingName={list.rows[0]?.game.opening?.name}
          empty={list.rows.length === 0}
        />
      )}
      {list.rows.length === 0 ? (
        !hasFilter(filter) && <p>No games yet.</p>
      ) : (
        <ul className="grid gap-3">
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
      {(list.hasMore || list.loadingMore) && (
        <Button
          variant="outline"
          className="justify-self-start"
          disabled={list.loadingMore}
          onClick={list.showMore}
        >
          {list.loadingMore ? "Loading..." : "Show more"}
        </Button>
      )}
    </section>
  );
}
