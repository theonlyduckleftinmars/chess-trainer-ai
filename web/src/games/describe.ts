import type { Game } from "@/lib/endpoints";
import { timeClassLabel } from "@/lib/vocab";

const results = { win: "Won", loss: "Lost", draw: "Draw" } as const;
const colors = { white: "White", black: "Black" } as const;
const severities = [
  ["inaccuracy", "inaccuracies"],
  ["mistake", "mistakes"],
  ["blunder", "blunders"],
] as const;

const MINUTE_MS = 60_000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;

export function unit(count: number, one: string, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`;
}

export function dayOf(playedAt: string, now = new Date()) {
  const played = new Date(playedAt);
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: played.getFullYear() === now.getFullYear() ? undefined : "numeric",
  }).format(played);
}

export function describeGame(game: Game, now = new Date()) {
  return [
    `${results[game.result]} as ${colors[game.user_color]}`,
    timeClassLabel(game.site, game.time_class),
    `${game.user_rating} vs ${game.opponent_rating}`,
    dayOf(game.played_at, now),
  ].join(", ");
}

export function countsText(counts: NonNullable<Game["counts"]>) {
  const parts = severities
    .filter(([one]) => counts[one] > 0)
    .map(([one, many]) => unit(counts[one], one, many));
  return parts.length === 0 ? "No mistakes" : parts.join(", ");
}

export function ago(iso: string, now = Date.now()) {
  const elapsed = now - new Date(iso).getTime();
  if (elapsed < MINUTE_MS) return "just now";
  if (elapsed < HOUR_MS) return `${Math.floor(elapsed / MINUTE_MS)} min ago`;
  if (elapsed < DAY_MS) {
    return `${unit(Math.floor(elapsed / HOUR_MS), "hour")} ago`;
  }
  return `${unit(Math.floor(elapsed / DAY_MS), "day")} ago`;
}
