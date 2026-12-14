import type { Side } from "../mastery";

const FILES = "abcdefgh";
const CELL = 100;

export const BOARD_SIDE = CELL * 8;

function fileAndRank(square: string) {
  return [FILES.indexOf(square[0]!), Number(square[1]) - 1] as const;
}

export function squareAt(index: number, side: Side) {
  const row = index >> 3;
  const column = index & 7;
  const file = side === "white" ? column : 7 - column;
  const rank = side === "white" ? 7 - row : row;
  return `${FILES[file]}${rank + 1}`;
}

export function isDark(square: string) {
  const [file, rank] = fileAndRank(square);
  return (file + rank) % 2 === 0;
}

export function centreOf(square: string, side: Side): [number, number] {
  const [file, rank] = fileAndRank(square);
  const white = side === "white";
  return [
    (white ? file : 7 - file) * CELL + CELL / 2,
    (white ? 7 - rank : rank) * CELL + CELL / 2,
  ];
}
