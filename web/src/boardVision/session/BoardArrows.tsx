import type { Side } from "../mastery";
import { BOARD_SIDE, centreOf } from "./boardGeometry";

export type BoardArrow = {
  readonly from: string;
  readonly to: string;
  readonly tone: "answer" | "try";
};

const TIP_GAP = 6;
const HEAD_LENGTH = 34;
const HEAD_HALF_WIDTH = 24;
const TAIL_GAP = 20;

function Arrow({ from, to, tone, side }: BoardArrow & { side: Side }) {
  const [x1, y1] = centreOf(from, side);
  const [x2, y2] = centreOf(to, side);
  const length = Math.hypot(x2 - x1, y2 - y1);
  const ux = (x2 - x1) / length;
  const uy = (y2 - y1) / length;
  const tipX = x2 - ux * TIP_GAP;
  const tipY = y2 - uy * TIP_GAP;
  const baseX = tipX - ux * HEAD_LENGTH;
  const baseY = tipY - uy * HEAD_LENGTH;
  const tried = tone === "try";

  return (
    <g
      data-tone={tone}
      className={
        tried
          ? "fill-board-try stroke-board-try opacity-90"
          : "fill-board-cobalt stroke-board-cobalt"
      }
    >
      <line
        x1={x1 + ux * TAIL_GAP}
        y1={y1 + uy * TAIL_GAP}
        x2={baseX}
        y2={baseY}
        strokeWidth={tried ? 12 : 16}
        strokeDasharray={tried ? "22 14" : undefined}
      />
      <polygon
        points={`${tipX},${tipY} ${baseX - uy * HEAD_HALF_WIDTH},${baseY + ux * HEAD_HALF_WIDTH} ${baseX + uy * HEAD_HALF_WIDTH},${baseY - ux * HEAD_HALF_WIDTH}`}
      />
    </g>
  );
}

export function BoardArrows({
  arrows,
  side,
}: {
  arrows: readonly BoardArrow[];
  side: Side;
}) {
  return (
    <svg
      aria-hidden="true"
      viewBox={`0 0 ${BOARD_SIDE} ${BOARD_SIDE}`}
      className="pointer-events-none absolute inset-0 z-4 size-full"
    >
      {arrows.map((arrow) => (
        <Arrow
          key={`${arrow.from}${arrow.to}${arrow.tone}`}
          {...arrow}
          side={side}
        />
      ))}
    </svg>
  );
}
