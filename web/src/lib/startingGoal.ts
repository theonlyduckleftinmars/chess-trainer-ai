import type { Game } from "@/lib/endpoints";
import type { Site, TimeClass } from "@/lib/vocab";

export function mostPlayedTimeClass(games: readonly Game[], site: Site) {
  const counts = new Map<TimeClass, number>();
  for (const game of games) {
    if (game.site === site) {
      counts.set(game.time_class, (counts.get(game.time_class) ?? 0) + 1);
    }
  }
  return [...counts].sort((a, b) => b[1] - a[1])[0]?.[0];
}

export function newestRating(
  games: readonly Game[],
  site: Site,
  timeClass: TimeClass,
) {
  return games.find((g) => g.site === site && g.time_class === timeClass)
    ?.user_rating;
}
