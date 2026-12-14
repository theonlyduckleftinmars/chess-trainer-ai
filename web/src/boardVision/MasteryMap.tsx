import { Mark, STATE_NAMES } from "./Glyphs";
import { SQUARES, tally, type Side, type Table } from "./mastery";

const FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];
const RANKS = ["1", "2", "3", "4", "5", "6", "7", "8"];
const SIDE_NAMES: Readonly<Record<Side, string>> = {
  white: "White",
  black: "Black",
};
const CELL = 100;
const SIDE = CELL * 8;

const edge = "font-mono text-xs leading-none text-muted";

function place(square: string, side: Side) {
  const file = FILES.indexOf(square[0]!);
  const rank = RANKS.indexOf(square[1]!);
  const white = side === "white";
  return {
    x: (white ? file : 7 - file) * CELL,
    y: (white ? 7 - rank : rank) * CELL,
    isDark: (file + rank) % 2 === 0,
  };
}

function description(table: Table, side: Side) {
  const count = tally(table);
  const parts = (["mastered", "known", "learning", "new"] as const).map(
    (state) => `${count[state]} ${STATE_NAMES[state].toLowerCase()}`,
  );
  return `Mastery map, seen from ${SIDE_NAMES[side]}'s side: ${parts.join(", ")}.`;
}

export function MasteryMap({ table, side }: { table: Table; side: Side }) {
  const white = side === "white";
  const files = white ? FILES : [...FILES].reverse();
  const ranks = white ? [...RANKS].reverse() : RANKS;
  const squares = SQUARES.map((square) => ({ square, ...place(square, side) }));

  return (
    <div className="grid grid-cols-[0.75rem_minmax(0,1fr)] grid-rows-[auto_1.125rem] gap-x-2">
      <div
        aria-hidden="true"
        className={`col-start-1 row-start-1 grid grid-rows-8 items-center py-0.5 text-right ${edge}`}
      >
        {ranks.map((rank) => (
          <span key={rank}>{rank}</span>
        ))}
      </div>
      <div className="col-start-2 row-start-1 overflow-hidden rounded-board border-2 border-board-frame">
        <svg
          viewBox={`0 0 ${SIDE} ${SIDE}`}
          role="img"
          aria-label={description(table, side)}
          className="block aspect-square h-auto w-full"
        >
          <rect width={SIDE} height={SIDE} className="fill-square-light" />
          {squares
            .filter(({ isDark }) => isDark)
            .map(({ square, x, y }) => (
              <rect
                key={square}
                x={x}
                y={y}
                width={CELL}
                height={CELL}
                className="fill-square-dark"
              />
            ))}
          {squares.map(({ square, x, y }) => (
            <g key={square} transform={`translate(${x} ${y})`}>
              <Mark state={table[square]?.state ?? "new"} />
            </g>
          ))}
        </svg>
      </div>
      <div
        aria-hidden="true"
        className={`col-start-2 row-start-2 grid grid-cols-8 items-end px-0.5 text-center ${edge}`}
      >
        {files.map((file) => (
          <span key={file}>{file}</span>
        ))}
      </div>
    </div>
  );
}
