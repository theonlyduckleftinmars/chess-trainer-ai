import { defaultPieces } from "react-chessboard";
import { cn } from "@/lib/utils";
import { useDragGesture, type Drag } from "./useDragGesture";

const FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];
const RANKS = ["8", "7", "6", "5", "4", "3", "2", "1"];

export function SquareLayer({
  orientation,
  onSquare,
  drag,
}: {
  orientation: "white" | "black";
  onSquare: (square: string) => void;
  drag?: Drag;
}) {
  const white = orientation === "white";
  const files = white ? FILES : FILES.toReversed();
  const ranks = white ? RANKS : RANKS.toReversed();
  const { held, copy, wasDragged, handlers } = useDragGesture(
    drag,
    files,
    ranks,
  );
  const Piece = held && defaultPieces[held.piece];

  return (
    <div
      aria-hidden="true"
      {...handlers}
      className="absolute inset-0 grid grid-cols-8 grid-rows-8 select-none"
    >
      {ranks.flatMap((rank) =>
        files.map((file) => (
          <div
            key={file + rank}
            data-tap={file + rank}
            onClick={() => {
              if (!wasDragged()) onSquare(file + rank);
            }}
            className={cn(
              "[-webkit-tap-highlight-color:transparent]",
              drag?.pieces.has(file + rank)
                ? "cursor-grab touch-none"
                : "cursor-pointer touch-manipulation",
            )}
          />
        )),
      )}
      {Piece && (
        <div
          ref={copy}
          style={{ transform: held.at }}
          className="pointer-events-none absolute top-0 left-0 size-[12.5%]"
        >
          <Piece />
        </div>
      )}
    </div>
  );
}
