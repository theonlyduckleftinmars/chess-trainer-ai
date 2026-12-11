const FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];
const RANKS = ["8", "7", "6", "5", "4", "3", "2", "1"];

export function SquareLayer({
  orientation,
  onSquare,
}: {
  orientation: "white" | "black";
  onSquare: (square: string) => void;
}) {
  const white = orientation === "white";
  const files = white ? FILES : FILES.toReversed();
  const ranks = white ? RANKS : RANKS.toReversed();

  return (
    <div
      aria-hidden="true"
      className="absolute inset-0 grid grid-cols-8 grid-rows-8"
    >
      {ranks.flatMap((rank) =>
        files.map((file) => (
          <div
            key={file + rank}
            data-tap={file + rank}
            onClick={() => onSquare(file + rank)}
            className="cursor-pointer touch-manipulation [-webkit-tap-highlight-color:transparent]"
          />
        )),
      )}
    </div>
  );
}
