import { nextStepMessages } from "@/lib/apiMessages";
import { isReviewing, type Game } from "@/lib/endpoints";
import type { GameFilter } from "@/lib/gameFilter";
import { hasFilter } from "./FilterLine";
import type { GameList } from "./useGameList";

const isReviewed = (game: Game) =>
  game.analysis_status === "done" && game.counts !== null;
const canStart = (game: Game) =>
  !isReviewing(game) && game.analysis_status !== "failed" && !game.counts;

export function nextStepFor({
  list,
  filter,
  page,
  paused,
  reviewsEnded,
}: {
  list: GameList;
  filter: GameFilter;
  page: number;
  paused: boolean;
  reviewsEnded: number;
}) {
  if (page !== 1 || hasFilter(filter) || !list.loaded || list.changing) {
    return null;
  }
  if (list.reviewing > 0) return null;
  const games = list.rows.map(({ game }) => game);
  const reviewed = games.some(isReviewed);
  const failed = games.some((game) => game.analysis_status === "failed");
  if (reviewsEnded > 0 && reviewed && !failed) return nextStepMessages.finished;
  if (paused) return reviewed ? nextStepMessages.limit : null;
  return !reviewed && games.some(canStart) ? nextStepMessages.review : null;
}

export function NextStep(props: Parameters<typeof nextStepFor>[0]) {
  const text = nextStepFor(props);
  return (
    text && (
      <p className="max-w-[65ch] border-t-2 border-foreground pt-3">{text}</p>
    )
  );
}
