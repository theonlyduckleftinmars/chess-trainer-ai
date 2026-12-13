import type { FlaggedMove, GameDetail } from "@/lib/endpoints";
import type { Severity } from "@/lib/vocab";
import { positionBefore, type Replay } from "./position";

const names: Record<Severity, string> = {
  inaccuracy: "Inaccuracy",
  mistake: "Mistake",
  blunder: "Blunder",
};

const withArticle: Record<Severity, string> = {
  inaccuracy: "an inaccuracy",
  mistake: "a mistake",
  blunder: "a blunder",
};

export const severityName = (severity: Severity) => names[severity];

export const severityMark: Record<Severity, string> = {
  inaccuracy: "?!",
  mistake: "?",
  blunder: "??",
};

export const moveNumber = (halfMove: number) => Math.ceil(halfMove / 2);

const percent = (chance: number) => `${Math.round(chance)}%`;

function mover(halfMove: number, color: GameDetail["user_color"]) {
  return (halfMove % 2 === 1) === (color === "white") ? "you" : "your opponent";
}

export function positionLabel(
  replayed: Replay,
  mistakes: readonly FlaggedMove[],
  position: number,
  color: GameDetail["user_color"],
) {
  const base =
    position === 0
      ? "Starting position."
      : `After move ${moveNumber(position)}: ${mover(position, color)} played ${replayed.sans[position - 1]}.`;
  const next = mistakes.find((m) => positionBefore(m) === position);
  return next
    ? `${base} Your next move, ${replayed.sans[position]}, was ${withArticle[next.severity]}.`
    : base;
}

export const humanArrowText = (san: string) =>
  `A black arrow shows ${san}, the move players near your goal most often play.`;

export function mistakeTitle(mistake: FlaggedMove, replayed: Replay) {
  return `Move ${moveNumber(mistake.half_move)}: you played ${replayed.sans[mistake.half_move - 1]}`;
}

export function chancesText(mistake: FlaggedMove) {
  return `Winning chances: ${percent(mistake.chance_before)} to ${percent(mistake.chance_after)}`;
}

export function graphLabel(
  chances: readonly number[],
  mistakes: readonly FlaggedMove[],
) {
  const found = new Intl.ListFormat("en", { type: "conjunction" })
    .format(
      mistakes.map((m) => `${m.severity} at move ${moveNumber(m.half_move)}`),
    )
    .replace(/^./, (first) => first.toUpperCase());
  return `Your winning chances, from ${percent(chances[0])} at the start to ${percent(chances[chances.length - 1])} at the end. ${mistakes.length === 0 ? "No mistakes." : `${found}.`}`;
}

export function unplayedMessage(replayed: Replay) {
  if (replayed.unplayed === 0) return null;
  return replayed.sans.length === 0
    ? "We couldn't read this game's moves."
    : `We couldn't read this game's moves after move ${moveNumber(replayed.sans.length)}. Showing the game up to there.`;
}
