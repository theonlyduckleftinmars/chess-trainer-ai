import {
  dueItems,
  kindOf,
  KINDS,
  type KindId,
  type Progress,
  type Side,
} from "../mastery";
import { LINES, type OpeningLine } from "./lines";

type Random = () => number;

export function sideOfLine(lineNo: number): Side {
  return lineNo % 2 === 1 ? "white" : "black";
}

export function isYourPly(ply: number, side: Side) {
  return (ply % 2 === 0) === (side === "white");
}

function kindsToPractise(progress: Progress, today: number) {
  const due = new Set(dueItems(progress, "play", today));
  return new Set(
    KINDS.filter(
      ({ id }) => progress.steps.play[id]?.state !== "mastered" || due.has(id),
    ).map(({ id }) => id as KindId),
  );
}

function weightOf(line: OpeningLine, side: Side, wanted: ReadonlySet<KindId>) {
  const yours = line.moves.filter((_, ply) => isYourPly(ply, side));
  return 1 + yours.filter(({ san }) => wanted.has(kindOf(san))).length;
}

export function pickLine(
  progress: Progress,
  today: number,
  side: Side,
  used: readonly OpeningLine[],
  random: Random = Math.random,
): OpeningLine {
  const fresh = LINES.filter((line) => !used.includes(line));
  const pool = fresh.length > 0 ? fresh : LINES;
  const wanted = kindsToPractise(progress, today);
  const weights = pool.map((line) => weightOf(line, side, wanted));
  let roll = random() * weights.reduce((sum, weight) => sum + weight, 0);
  const at = weights.findIndex((weight) => (roll -= weight) < 0);
  return pool[at === -1 ? pool.length - 1 : at]!;
}
