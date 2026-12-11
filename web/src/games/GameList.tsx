import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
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
    return (
      <p role="status" className="py-3 text-muted-foreground">
        Loading your games...
      </p>
    );
  }
  const { failure } = list;
  if (failure && !list.loaded) {
    return <FailureNotice error={failure.error} onRetry={failure.retry} />;
  }

  return (
    <section aria-label="Games" className="grid gap-4">
      <LimitLine reached={paused} />
      {hasFilter(filter) && (
        <FilterLine
          filter={filter}
          openingName={list.rows[0]?.game.opening?.name}
          empty={list.rows.length === 0}
        />
      )}
      {list.rows.length === 0 ? (
        !hasFilter(filter) && (
          <p className="border-t-2 border-foreground py-4">No games yet.</p>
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
      {(list.hasMore || list.loadingMore) && (
        <FormButton
          variant="outline"
          className="mt-2 justify-self-start"
          busy={list.loadingMore}
          busyLabel="Loading..."
          onClick={list.showMore}
        >
          Show more
        </FormButton>
      )}
    </section>
  );
}
