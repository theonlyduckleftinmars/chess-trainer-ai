import { Chess } from "chess.js";
import { ChevronRight } from "lucide-react";
import { PIECE_NAMES } from "./moves";

const SIDES = [
  ["w", "White"],
  ["b", "Black"],
] as const;

export function piecesIn(fen: string, side: "w" | "b") {
  const found = new Chess(fen)
    .board()
    .flat()
    .flatMap((piece) => (piece && piece.color === side ? [piece] : []));
  return Object.entries(PIECE_NAMES).flatMap(([kind, title]) => {
    const squares = found
      .filter((piece) => piece.type === kind)
      .map((piece) => piece.square)
      .toSorted();
    if (squares.length === 0) return [];
    const name = title.toLowerCase();
    return [`${squares.length > 1 ? `${name}s` : name} ${squares.join(", ")}`];
  });
}

export function PiecesList({ fen }: { fen: string }) {
  return (
    <details className="group">
      <summary className="flex min-h-11 cursor-pointer items-center gap-2 rounded-md font-semibold outline-none focus-visible:ring-[3px] focus-visible:ring-ring">
        <ChevronRight
          aria-hidden="true"
          strokeWidth={1.75}
          className="size-5 group-open:rotate-90"
        />
        Pieces on the board
      </summary>
      <ul className="grid gap-2 pt-1 pb-2">
        {SIDES.map(([side, name]) => (
          <li key={side}>
            <span className="font-semibold">{name}:</span>{" "}
            {piecesIn(fen, side).join("; ")}.
          </li>
        ))}
      </ul>
    </details>
  );
}
