import { dayOf } from "@/games/describe";
import type { Checked, Puzzle, PuzzleAnswer } from "@/lib/puzzles";
import { colorNames, siteNames, timeClassLabel } from "@/lib/vocab";
import type { MistakeType } from "@/lib/vocab";

const WENT_WRONG: Record<MistakeType, string> = {
  missed_mate: "In the game you missed a checkmate.",
  allowed_mate: "In the game you allowed a checkmate.",
  left_piece: "In the game you left a piece to be taken.",
  missed_piece: "In the game you missed winning a piece.",
  left_pawn: "In the game you left a pawn to be taken.",
  missed_pawn: "In the game you missed winning a pawn.",
  stalemate: "In the game you gave stalemate.",
  other: "In the game your move made the position worse.",
};

const NOT_CHECKED = new Map([
  ["busy", "We couldn't check that move because another check was running."],
  ["engine_failed", "We couldn't check that move because the engine stopped."],
]);
const NOT_CHECKED_ANY = "We couldn't check that move.";
const NOT_COUNTED = "It wasn't counted as wrong. Try it again.";

const percent = (chance: number) => `${Math.round(chance)}%`;

export function contextText(puzzle: Puzzle) {
  const game = `From your ${timeClassLabel(puzzle.site, puzzle.time_class).toLowerCase()} game on ${siteNames[puzzle.site]}, ${dayOf(puzzle.played_at)}.`;
  const side = `You play ${colorNames[puzzle.your_color]}.`;
  const last = puzzle.previous_san
    ? `Your opponent just played ${puzzle.previous_san}.`
    : "You move first.";
  return `${game} ${side} ${last} Find a better move than the one you played.`;
}

export function boardLabel(puzzle: Puzzle) {
  const after = puzzle.previous_san ? ` after ${puzzle.previous_san}` : "";
  return `${colorNames[puzzle.your_color]} to move${after}.`;
}

export function answerLabel(answer: PuzzleAnswer) {
  return `The position before your move. The better move was ${answer.best_san}. In the game you played ${answer.game_san}.`;
}

export function hintText(puzzle: Puzzle, hint: 1 | 2) {
  return hint === 1
    ? WENT_WRONG[puzzle.type]
    : `Move your ${puzzle.hint_piece} on ${puzzle.hint_square}.`;
}

export function chancesText(before: number, after: number) {
  return Math.round(before) === Math.round(after)
    ? `Your winning chance stays at ${percent(before)}.`
    : `Your winning chance goes from ${percent(before)} to ${percent(after)}.`;
}

function replyText(reply: string | null) {
  return reply ? ` Your opponent's best reply would be ${reply}.` : "";
}

type Strike = { band: string; sticker: string };

const STRIKES: Partial<
  Record<Checked["result"], { plain: Strike; hinted: Strike }>
> = {
  solved: {
    plain: { band: "SOLVED!", sticker: "SOLVED" },
    hinted: { band: "FOUND IT!", sticker: "FOUND IT" },
  },
};

export function strikeFor(
  result: Checked["result"],
  hints: number,
): Strike | null {
  const words = STRIKES[result];
  if (!words) return null;
  return hints > 0 ? words.hinted : words.plain;
}

export type Tone = "good" | "wrong" | "unchecked";

export function resultOf(checked: Checked): { tone: Tone; text: string } {
  const after = checked.chance_after ?? checked.chance_before;
  const chances = chancesText(checked.chance_before, after);
  switch (checked.result) {
    case "solved":
      return { tone: "good", text: `Solved. ${chances}` };
    case "game_move":
      return {
        tone: "wrong",
        text: `That's the move you played in the game. ${chances}${replyText(checked.reply)}`,
      };
    case "not_good":
      return {
        tone: "wrong",
        text: `Not quite. ${chances}${replyText(checked.reply)}`,
      };
    case "revealed":
      return { tone: "good", text: "Here is the answer." };
    case "not_checked":
      return {
        tone: "unchecked",
        text: `${NOT_CHECKED.get(checked.reason ?? "") ?? NOT_CHECKED_ANY} ${NOT_COUNTED}`,
      };
  }
}
