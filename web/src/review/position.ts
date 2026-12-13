import { Chess } from "chess.js";
import type { FlaggedMove } from "@/lib/endpoints";
import { severities, type Severity } from "@/lib/vocab";

export type Squares = { from: string; to: string };

export type Replay = {
  fens: string[];
  sans: string[];
  squares: Squares[];
  unplayed: number;
};

export type HumanArrow = Squares & { san: string };

export type BoardView = {
  fen: string;
  played: Squares | null;
  better: Squares | null;
  human: HumanArrow | null;
  flag?: Severity;
};

export type KeyKind = "better" | "goal" | "played";

export function keyRowsFor(mistakes: readonly FlaggedMove[]): KeyKind[] {
  if (mistakes.length === 0) return [];
  const goal = mistakes.some((m) => (m.human_moves?.length ?? 0) > 0);
  return goal ? ["better", "goal", "played"] : ["better", "played"];
}

export const severitiesIn = (mistakes: readonly FlaggedMove[]) =>
  severities.filter((severity) =>
    mistakes.some((mistake) => mistake.severity === severity),
  );

const UCI = /^([a-h][1-8])([a-h][1-8])([qrbn])?$/;

export function tryMove(chess: Chess, uci: string | null) {
  const found = uci === null ? null : UCI.exec(uci);
  if (!found) return null;
  try {
    return chess.move({ from: found[1], to: found[2], promotion: found[3] });
  } catch {
    return null;
  }
}

export function replay(moves: readonly string[]): Replay {
  const chess = new Chess();
  const fens = [chess.fen()];
  const sans: string[] = [];
  const squares: Squares[] = [];
  for (const uci of moves) {
    const move = tryMove(chess, uci);
    if (!move) break;
    fens.push(chess.fen());
    sans.push(move.san);
    squares.push({ from: move.from, to: move.to });
  }
  return { fens, sans, squares, unplayed: moves.length - sans.length };
}

export const lastPosition = (replayed: Replay) => replayed.fens.length - 1;

export const positionBefore = (mistake: FlaggedMove) => mistake.half_move - 1;

export function playableMistakes(
  flagged: readonly FlaggedMove[],
  replayed: Replay,
) {
  return flagged
    .filter((mistake) => mistake.half_move <= replayed.sans.length)
    .toSorted((a, b) => a.half_move - b.half_move);
}

export function openingPosition(
  mistakes: readonly FlaggedMove[],
  replayed: Replay,
) {
  return mistakes.length > 0
    ? positionBefore(mistakes[0])
    : Math.min(1, lastPosition(replayed));
}

export function clampPosition(position: number, replayed: Replay) {
  return Math.max(0, Math.min(position, lastPosition(replayed)));
}

export function currentMistake(
  mistakes: readonly FlaggedMove[],
  position: number,
) {
  return mistakes.findLastIndex((m) => positionBefore(m) <= position);
}

export function nextMistake(
  mistakes: readonly FlaggedMove[],
  position: number,
) {
  const found = mistakes.find((m) => positionBefore(m) > position);
  return found && positionBefore(found);
}

export function previousMistake(
  mistakes: readonly FlaggedMove[],
  position: number,
) {
  const found = mistakes.findLast((m) => positionBefore(m) < position);
  return found && positionBefore(found);
}

const sameSquares = (a: Squares | null, b: Squares) =>
  a !== null && a.from === b.from && a.to === b.to;

const fileOf = (square: string) => square.charCodeAt(0);
const rankOf = (square: string) => Number(square[1]);

function knightCorner({ from, to }: Squares) {
  const across = Math.abs(fileOf(to) - fileOf(from));
  const up = Math.abs(rankOf(to) - rankOf(from));
  if (across * up !== 2) return null;
  return across > up ? to[0] + from[1] : from[0] + to[1];
}

const lastLegOfKnightArrow = (better: Squares | null, goal: Squares) =>
  better !== null &&
  goal.to === better.to &&
  goal.from === knightCorner(better);

export function humanArrow(
  fen: string,
  top: NonNullable<FlaggedMove["human_moves"]>[number] | undefined,
  shown: (Squares | null)[],
  better: Squares | null,
): HumanArrow | null {
  const move = top && tryMove(new Chess(fen), top.uci);
  if (!top || !move) return null;
  const squares = { from: move.from, to: move.to };
  return shown.some((other) => sameSquares(other, squares)) ||
    lastLegOfKnightArrow(better, squares)
    ? null
    : { ...squares, san: top.san };
}

export function boardView(
  replayed: Replay,
  mistakes: readonly FlaggedMove[],
  position: number,
): BoardView {
  const fen = replayed.fens[position];
  const mistake = mistakes.find((m) => positionBefore(m) === position);
  if (!mistake) return { fen, played: null, better: null, human: null };
  const better = tryMove(new Chess(fen), mistake.best_move);
  const played = replayed.squares[position];
  const betterSquares = better && { from: better.from, to: better.to };
  return {
    fen,
    played,
    better: betterSquares,
    human: humanArrow(
      fen,
      mistake.human_moves?.[0],
      [betterSquares, played],
      betterSquares,
    ),
    flag: mistake.severity,
  };
}
