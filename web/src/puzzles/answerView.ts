import { Chess } from "chess.js";
import type { PuzzleAnswer } from "@/lib/puzzles";
import type { Severity } from "@/lib/vocab";
import {
  humanArrow,
  tryMove,
  type BoardView,
  type KeyKind,
  type Squares,
} from "@/review/position";

function squaresOf(fen: string, uci: string): Squares | null {
  const move = tryMove(new Chess(fen), uci);
  return move && { from: move.from, to: move.to };
}

export function answerView(
  fen: string,
  answer: PuzzleAnswer,
  flag: Severity,
): BoardView {
  const better = squaresOf(fen, answer.best_move);
  const played = squaresOf(fen, answer.game_move);
  return {
    fen,
    played,
    better,
    human: humanArrow(fen, answer.human_moves?.[0], [better, played], better),
    flag,
  };
}

export const answerKey = (view: BoardView): KeyKind[] =>
  view.human ? ["better", "goal", "played"] : ["better", "played"];
