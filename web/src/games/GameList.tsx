import { FailureNotice } from "@/components/FailureNotice";
import { Button } from "@/components/ui/button";
import { GameRow } from "./GameRow";
import { LimitLine } from "./LimitLine";
import type { GameList as List } from "./useGameList";

export function GameList({
  list,
  paused,
  onLimitReached,
}: {
  list: List;
  paused: boolean;
  onLimitReached: () => void;
}) {
  if (list.pending) {
    return <p role="status">Loading your games...</p>;
  }
  const { failure } = list;
  if (failure && list.rows.length === 0) {
    return <FailureNotice error={failure.error} onRetry={failure.retry} />;
  }

  return (
    <section aria-label="Games" className="grid gap-3">
      <LimitLine reached={paused} />
      {list.rows.length === 0 ? (
        <p>No games yet.</p>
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
