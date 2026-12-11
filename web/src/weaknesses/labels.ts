import type { Weaknesses } from "@/lib/endpoints";
import type { MistakeType, Phase } from "@/lib/vocab";

type Counts = Weaknesses["phases"][number]["flagged"];
type TypeRow = Weaknesses["types"][number];

export const phaseNames: Record<Phase, string> = {
  opening: "Opening",
  middlegame: "Middlegame",
  endgame: "Endgame",
};

export const typeNames: Record<MistakeType, string> = {
  missed_mate: "Missed a checkmate",
  allowed_mate: "Allowed a checkmate",
  left_piece: "Left a piece to be taken",
  missed_piece: "Missed winning a piece",
  left_pawn: "Left a pawn to be taken",
  missed_pawn: "Missed winning a pawn",
  stalemate: "Gave stalemate",
  other: "Made the position worse",
};

export const totalOf = (counts: Counts) =>
  counts.inaccuracy + counts.mistake + counts.blunder;

export function per100(counts: Counts, yourMoves: number) {
  return yourMoves === 0
    ? null
    : ((totalOf(counts) * 100) / yourMoves).toFixed(1);
}

export function goalParts(row: TypeRow) {
  return [
    { word: "rare", count: row.rare_at_goal },
    { word: "also played", count: row.also_at_goal },
    { word: "unknown", count: row.unknown_at_goal },
  ].filter((part) => part.count > 0);
}
