import { Chess } from "chess.js";
import type { Side } from "../mastery";
import type { OpeningLine } from "./lines";

export type Pieces = Readonly<Record<string, string>>;

const NAMES: Readonly<Record<string, string>> = {
  P: "pawn",
  N: "knight",
  B: "bishop",
  R: "rook",
  Q: "queen",
  K: "king",
};

function piecesOf(chess: Chess): Pieces {
  return Object.fromEntries(
    chess
      .board()
      .flat()
      .flatMap((cell) =>
        cell ? [[cell.square, `${cell.color}${cell.type.toUpperCase()}`]] : [],
      ),
  );
}

export function framesOf(line: OpeningLine): readonly Pieces[] {
  const chess = new Chess();
  const frames = [piecesOf(chess)];
  for (const { from, to } of line.moves) {
    chess.move({ from, to });
    frames.push(piecesOf(chess));
  }
  return frames;
}

export function ownsPiece(code: string | undefined, side: Side) {
  return code?.[0] === side[0];
}

export function describeSquare(code: string | undefined, picked: boolean) {
  if (!code) return "Empty square";
  const colour = code[0] === "w" ? "White" : "Black";
  return `${colour} ${NAMES[code[1]!]}${picked ? ", picked" : ""}`;
}
