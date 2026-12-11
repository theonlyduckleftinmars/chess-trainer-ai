import { Chess, type Move, type PieceSymbol, type Square } from "chess.js";
import type { Marks } from "@/review/marks";

export type Candidate = {
  uci: string;
  from: string;
  to: string;
  piece: PieceSymbol;
  promotion?: PieceSymbol;
  capture: boolean;
  text: string;
};

export const PIECE_NAMES: Record<PieceSymbol, string> = {
  k: "King",
  q: "Queen",
  r: "Rook",
  b: "Bishop",
  n: "Knight",
  p: "Pawn",
};
const PIECE_ORDER = "kqrbnp";
const PROMOTION_ORDER = "qrbn";

function describe(move: Move) {
  const piece = PIECE_NAMES[move.piece];
  const action = move.isKingsideCastle()
    ? `${piece} ${move.from} castles kingside to ${move.to}`
    : move.isQueensideCastle()
      ? `${piece} ${move.from} castles queenside to ${move.to}`
      : move.isEnPassant()
        ? `${piece} ${move.from} takes en passant on ${move.to}`
        : move.isCapture()
          ? `${piece} ${move.from} takes ${move.to}`
          : `${piece} ${move.from} to ${move.to}`;
  const promotes = move.promotion
    ? `, promotes to ${PIECE_NAMES[move.promotion].toLowerCase()}`
    : "";
  return `${action}${promotes} (${move.san.replace(/[+#]$/, "")})`;
}

function toCandidate(move: Move): Candidate {
  return {
    uci: move.from + move.to + (move.promotion ?? ""),
    from: move.from,
    to: move.to,
    piece: move.piece,
    promotion: move.promotion,
    capture: move.isCapture(),
    text: describe(move),
  };
}

const order = (a: Candidate, b: Candidate) =>
  PIECE_ORDER.indexOf(a.piece) - PIECE_ORDER.indexOf(b.piece) ||
  a.from.localeCompare(b.from) ||
  a.to.localeCompare(b.to) ||
  PROMOTION_ORDER.indexOf(a.promotion ?? "") -
    PROMOTION_ORDER.indexOf(b.promotion ?? "");

export function analyse(fen: string) {
  const chess = new Chess(fen);
  const candidates = chess
    .moves({ verbose: true })
    .map(toCandidate)
    .toSorted(order);
  const own = new Map<string, string>(
    chess
      .board()
      .flat()
      .flatMap((found) =>
        found && found.color === chess.turn()
          ? [[found.square, found.color + found.type.toUpperCase()] as const]
          : [],
      ),
  );
  return { candidates, own };
}

export function afterMove(fen: string, move: Candidate) {
  const chess = new Chess(fen);
  chess.move({ from: move.from, to: move.to, promotion: move.promotion });
  return chess.fen();
}

export function withoutPiece(fen: string, square: string) {
  const chess = new Chess(fen);
  chess.remove(square as Square);
  return chess.fen();
}

export function marksFor(
  candidates: readonly Candidate[],
  picked: string | null,
  hint: string | null,
): Marks {
  const targets = candidates.filter(
    (c) => picked !== null && c.from === picked,
  );
  return {
    ...(hint === null ? {} : { [hint]: "hint" }),
    ...Object.fromEntries(
      targets.map((c) => [c.to, c.capture ? "capture" : "target"]),
    ),
    ...(picked === null ? {} : { [picked]: "select" }),
  } as Marks;
}

export function targetMove(
  candidates: readonly Candidate[],
  from: string,
  to: string,
) {
  const found = candidates.filter((c) => c.from === from && c.to === to);
  return found.find((c) => c.promotion === "q") ?? found[0];
}
