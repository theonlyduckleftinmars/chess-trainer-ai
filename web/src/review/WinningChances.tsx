import {
  Area,
  ComposedChart,
  Line,
  ReferenceDot,
  ReferenceLine,
  XAxis,
  YAxis,
} from "recharts";
import type { FlaggedMove } from "@/lib/endpoints";
import type { Severity } from "@/lib/vocab";
import { graphLabel, moveNumber, severityMark } from "./labels";
import { positionBefore } from "./position";

const TICK_EVERY = 20;
const MARGIN = { top: 24, right: 12, bottom: 0, left: 0 };
const AXIS_WIDTH = 44;
const TICK_SIZE = 12;
const AXIS = {
  stroke: "var(--input)",
  tick: { fontSize: TICK_SIZE, fill: "var(--muted-foreground)" },
};
const MARK_RADIUS = 5.5;
const MARK_GAP = 6;
const MARK_COLOURS = {
  inaccuracy: { shape: "var(--sun-ring)", text: "var(--sun-text)" },
  mistake: { shape: "var(--orange)", text: "var(--orange-text)" },
  blunder: { shape: "var(--coral)", text: "var(--coral-text)" },
} as const;

export function positionAt(offset: number, width: number, last: number) {
  const plot = width - MARGIN.left - AXIS_WIDTH - MARGIN.right;
  if (plot <= 0) return 0;
  const fraction = (offset - MARGIN.left - AXIS_WIDTH) / plot;
  return Math.max(0, Math.min(last, Math.round(fraction * last)));
}

function ticks(last: number) {
  const step = TICK_EVERY * Math.max(1, Math.ceil(last / (TICK_EVERY * 6)));
  return Array.from(
    { length: Math.floor(last / step) + 1 },
    (_, i) => i * step,
  );
}

function Marker({
  cx,
  cy,
  severity,
}: {
  cx?: number;
  cy?: number;
  severity: Severity;
}) {
  if (cx === undefined || cy === undefined) return <g />;
  const size = MARK_RADIUS * 2;
  const colours = MARK_COLOURS[severity];
  return (
    <g>
      {severity === "inaccuracy" && (
        <circle
          cx={cx}
          cy={cy}
          r={MARK_RADIUS - 1}
          fill="var(--paper)"
          stroke={colours.shape}
          strokeWidth={2}
        />
      )}
      {severity === "mistake" && (
        <circle
          cx={cx}
          cy={cy}
          r={MARK_RADIUS}
          fill={colours.shape}
          stroke="var(--paper)"
          strokeWidth={1.5}
        />
      )}
      {severity === "blunder" && (
        <rect
          x={cx - MARK_RADIUS}
          y={cy - MARK_RADIUS}
          width={size}
          height={size}
          transform={`rotate(45 ${cx} ${cy})`}
          fill={colours.shape}
          stroke="var(--paper)"
          strokeWidth={1.5}
        />
      )}
      <text
        x={cx}
        y={cy - MARK_RADIUS - MARK_GAP}
        textAnchor="middle"
        fontSize={TICK_SIZE}
        fontWeight={500}
        fill={colours.text}
        className="font-mono max-sm:hidden"
      >
        {severityMark[severity]}
      </text>
    </g>
  );
}

export function WinningChances({
  chances,
  mistakes,
  position,
  onSelect,
}: {
  chances: readonly number[];
  mistakes: readonly FlaggedMove[];
  position: number;
  onSelect: (position: number) => void;
}) {
  const last = chances.length - 1;
  const data = chances.map((chance, index) => ({ position: index, chance }));

  return (
    <div
      role="img"
      aria-label={graphLabel(chances, mistakes)}
      className="cursor-pointer"
      onClick={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        onSelect(positionAt(event.clientX - box.left, box.width, last));
      }}
    >
      <ComposedChart
        responsive
        className="pointer-events-none"
        accessibilityLayer={false}
        data={data}
        style={{ width: "100%", height: "10rem" }}
        margin={MARGIN}
        cursor="pointer"
      >
        <XAxis
          dataKey="position"
          type="number"
          domain={[0, last]}
          ticks={ticks(last)}
          tickFormatter={(index: number) => String(moveNumber(index))}
          {...AXIS}
        />
        <YAxis
          domain={[0, 100]}
          ticks={[0, 50, 100]}
          tickFormatter={(chance: number) => `${chance}%`}
          width={AXIS_WIDTH}
          {...AXIS}
        />
        <Area
          dataKey="chance"
          type="linear"
          baseValue={0}
          fill="var(--secondary)"
          stroke="none"
          activeDot={false}
          isAnimationActive={false}
        />
        <ReferenceLine y={50} stroke="var(--input)" strokeDasharray="4 4" />
        <Line
          dataKey="chance"
          dot={false}
          activeDot={false}
          isAnimationActive={false}
          stroke="var(--foreground)"
          strokeWidth={2}
        />
        <ReferenceLine x={position} stroke="var(--spot)" strokeWidth={2} />
        {mistakes.map((mistake) => (
          <ReferenceDot
            key={mistake.half_move}
            x={positionBefore(mistake)}
            y={chances[positionBefore(mistake)]}
            r={MARK_RADIUS}
            shape={<Marker severity={mistake.severity} />}
          />
        ))}
      </ComposedChart>
    </div>
  );
}
