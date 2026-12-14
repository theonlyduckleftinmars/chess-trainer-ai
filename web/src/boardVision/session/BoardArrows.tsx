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
const TRY_WIDTH = 12;
const TRY_DASHES = "22 14";
const HALO = 4;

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
  const tail = [x1 + ux * TAIL_GAP, y1 + uy * TAIL_GAP] as const;
  const head = `${tipX},${tipY} ${baseX - uy * HEAD_HALF_WIDTH},${baseY + ux * HEAD_HALF_WIDTH} ${baseX + uy * HEAD_HALF_WIDTH},${baseY - ux * HEAD_HALF_WIDTH}`;

  return (
    <g
      data-tone={tone}
      className={
        tried
          ? "fill-board-try stroke-board-try opacity-90"
          : "fill-board-cobalt stroke-board-cobalt"
      }
    >
      {tried && (
        <g
          data-halo=""
          className="fill-board-label stroke-board-label"
          strokeLinejoin="round"
        >
          <line
            x1={tail[0]}
            y1={tail[1]}
            x2={baseX}
            y2={baseY}
            strokeWidth={TRY_WIDTH + 2 * HALO}
            strokeDasharray={TRY_DASHES}
          />
          <polygon points={head} strokeWidth={2 * HALO} />
        </g>
      )}
      <line
        x1={tail[0]}
        y1={tail[1]}
        x2={baseX}
        y2={baseY}
        strokeWidth={tried ? TRY_WIDTH : 16}
        strokeDasharray={tried ? TRY_DASHES : undefined}
      />
      <polygon points={head} />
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
