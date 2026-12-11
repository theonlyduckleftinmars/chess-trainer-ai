import { dayOf } from "@/games/describe";
import type { BotGame } from "@/lib/botGames";
import { colorNames, timeClassLabel } from "@/lib/vocab";

export const MOVE_CAP = 300;

const endings: Record<NonNullable<BotGame["ending"]>, string> = {
  checkmate: "by checkmate",
  stalemate: "by stalemate",
  repetition: "because the same position came up five times",
  fifty_moves: "after 75 moves without a capture or a pawn move",
  insufficient_material: "by insufficient material",
  move_cap: `at the move cap of ${MOVE_CAP} half-moves`,
};

export function outcome(game: BotGame) {
  if (game.result === null) return null;
  if (game.result === "draw") return "Draw";
  return game.result === game.your_color ? "Your bot won" : "The goal bot won";
}

export function yourResult(game: BotGame) {
  if (game.result === null) return null;
  if (game.result === "draw") return "Draw";
  return game.result === game.your_color ? "Your bot won" : "Your bot lost";
}

export function resultText(game: BotGame) {
  const won = outcome(game);
  return won && game.ending && `${won} ${endings[game.ending]}.`;
}

export function yourBotText(game: BotGame) {
  return game.your_source === "shadow"
    ? "fitted to your games"
    : `a typical ${game.your_rating} player`;
}

export function describeBotGame(game: BotGame, now = new Date()) {
  const yours = yourResult(game);
  const side = `as ${colorNames[game.your_color]}`;
  return [
    yours ? `${yours} ${side}` : `Bot game ${side}`,
    timeClassLabel(game.site, game.time_class),
    `${game.your_rating} vs ${game.goal_rating}`,
    dayOf(game.created_at, now),
  ].join(", ");
}

export function mover(halfMove: number, game: BotGame) {
  return (halfMove % 2 === 1) === (game.your_color === "white")
    ? "your bot"
    : "the goal bot";
}

export function positionText(
  sans: readonly string[],
  position: number,
  game: BotGame,
) {
  return position === 0
    ? "Starting position."
    : `After move ${Math.ceil(position / 2)}: ${mover(position, game)} played ${sans[position - 1]}.`;
}
