import type { Game } from "@/lib/endpoints";
import { colorNames, timeClassLabel } from "@/lib/vocab";

const results = { win: "Won", loss: "Lost", draw: "Draw" } as const;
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

export function gameParts(game: Game, now = new Date()) {
  return {
    result: results[game.result],
    side: `as ${colorNames[game.user_color]}`,
    timeClass: timeClassLabel(game.site, game.time_class),
    ratings: `${game.user_rating} vs ${game.opponent_rating}`,
    day: dayOf(game.played_at, now),
  };
}

export function describeGame(game: Game, now = new Date()) {
  const { result, side, timeClass, ratings, day } = gameParts(game, now);
  return [`${result} ${side}`, timeClass, ratings, day].join(", ");
}

export function countParts(counts: NonNullable<Game["counts"]>) {
  return severities
    .filter(([one]) => counts[one] > 0)
    .map(([one, many]) => ({
      severity: one,
      text: unit(counts[one], one, many),
    }));
}

export function countsText(counts: NonNullable<Game["counts"]>) {
  const parts = countParts(counts);
  return parts.length === 0
    ? "No mistakes"
    : parts.map((part) => part.text).join(", ");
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
