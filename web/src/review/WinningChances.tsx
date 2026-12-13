import { m } from "motion/react";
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
import { chartMove, graphLabel } from "./labels";
import { EASE } from "./motion";
import { positionBefore } from "./position";
import { useNarrow } from "./useNarrow";
import { useReducedMotion } from "./useReducedMotion";

const MARGIN = { top: 8, right: 12, bottom: 0, left: 0 };
const AXIS_WIDTH = 48;
const AXIS_WIDTH_PHONE = 40;
const PLOT_HEIGHT = 168;
const PLOT_HEIGHT_PHONE = 140;
const X_AXIS_HEIGHT = 24;
const MARKER_REACH = 6;
const MARKER_SECONDS = 0.3;
const TICK_SIZE = 12;
const AXIS = {
  axisLine: false,
  tickLine: false,
  tickSize: 0,
  tick: {
    fontSize: TICK_SIZE,
    fill: "var(--muted)",
    fontFamily: "var(--font-mono)",
  },
} as const;
const HALF = 7;
const OUTLINE = 1.5;
const RING = 2.6;
const FILL = {
  mistake: "var(--orange)",
  blunder: "var(--coral)",
} as const;

export function positionAt(
  offset: number,
  width: number,
  last: number,
  axis = AXIS_WIDTH,
) {
  const plot = width - MARGIN.left - axis - MARGIN.right;
  if (plot <= 0) return 0;
  const fraction = (offset - MARGIN.left - axis) / plot;
  return Math.max(0, Math.min(last, Math.round(fraction * last)));
}

export function tickPositions(mistakes: readonly FlaggedMove[], last: number) {
  return [...new Set([0, ...mistakes.map(positionBefore), last])].toSorted(
    (a, b) => a - b,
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
  if (severity === "inaccuracy") {
    return (
      <circle
        data-shape="ring"
        cx={cx}
        cy={cy}
        r={HALF - RING / 2}
        fill="none"
        stroke="var(--sun-ring)"
        strokeWidth={RING}
      />
    );
  }
  if (severity === "mistake") {
    return (
      <circle
        data-shape="disc"
        cx={cx}
        cy={cy}
        r={HALF}
        fill={FILL.mistake}
        stroke="var(--paper)"
        strokeWidth={OUTLINE}
      />
    );
  }
  return (
    <polygon
      data-shape="diamond"
      points={`${cx},${cy - HALF} ${cx + HALF},${cy} ${cx},${cy + HALF} ${cx - HALF},${cy}`}
      fill={FILL.blunder}
      stroke="var(--paper)"
      strokeWidth={OUTLINE}
      strokeLinejoin="round"
    />
  );
}

function CurrentMarker({
  fraction,
  axis,
  plotHeight,
}: {
  fraction: number;
  axis: number;
  plotHeight: number;
}) {
  const reduced = useReducedMotion();
  const left = `${fraction * 100}%`;
  return (
    <span
      aria-hidden="true"
      className="pointer-events-none absolute"
      style={{
        left: MARGIN.left + axis,
        right: MARGIN.right,
        top: MARGIN.top - MARKER_REACH,
        height: plotHeight + 2 * MARKER_REACH,
      }}
    >
      {reduced ? (
        <span
          data-current-marker=""
          className="absolute inset-y-0 -ml-px w-0.5 bg-cobalt"
          style={{ left }}
        />
      ) : (
        <m.span
          data-current-marker=""
          className="absolute inset-y-0 -ml-px w-0.5 bg-cobalt"
          initial={false}
          animate={{ left }}
          transition={{ duration: MARKER_SECONDS, ease: EASE }}
        />
      )}
    </span>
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
  const narrow = useNarrow();
  const axis = narrow ? AXIS_WIDTH_PHONE : AXIS_WIDTH;
  const plotHeight = narrow ? PLOT_HEIGHT_PHONE : PLOT_HEIGHT;
  const last = chances.length - 1;
  const data = chances.map((chance, index) => ({ position: index, chance }));

  return (
    <div
      role="img"
      aria-label={graphLabel(chances, mistakes)}
      className="relative cursor-pointer"
      onClick={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        onSelect(positionAt(event.clientX - box.left, box.width, last, axis));
      }}
    >
      <ComposedChart
        responsive
        className="pointer-events-none"
        accessibilityLayer={false}
        data={data}
        style={{
          width: "100%",
          height: MARGIN.top + plotHeight + X_AXIS_HEIGHT,
        }}
        margin={MARGIN}
        cursor="pointer"
      >
        <XAxis
          dataKey="position"
          type="number"
          domain={[0, last]}
          ticks={tickPositions(mistakes, last)}
          interval="preserveStartEnd"
          tickFormatter={(index: number) => String(chartMove(index, last))}
          height={X_AXIS_HEIGHT}
          tickMargin={10}
          {...AXIS}
        />
        <YAxis
          domain={[0, 100]}
          ticks={[0, 50, 100]}
          tickFormatter={(chance: number) => `${chance}%`}
          width={axis}
          tickMargin={narrow ? 8 : 10}
          {...AXIS}
        />
        <Area
          dataKey="chance"
          type="linear"
          baseValue={0}
          fill="var(--ink)"
          fillOpacity={0.07}
          stroke="none"
          activeDot={false}
          isAnimationActive={false}
        />
        <ReferenceLine y={100} stroke="var(--line)" />
        <ReferenceLine y={0} stroke="var(--line)" />
        <ReferenceLine
          y={50}
          stroke="var(--line-strong)"
          strokeDasharray="3 4"
        />
        <Line
          dataKey="chance"
          dot={false}
          activeDot={false}
          isAnimationActive={false}
          stroke="var(--ink)"
          strokeWidth={1.6}
          strokeLinejoin="round"
        />
        {mistakes.map((mistake) => (
          <ReferenceDot
            key={mistake.half_move}
            x={positionBefore(mistake)}
            y={chances[positionBefore(mistake)]}
            r={HALF}
            shape={<Marker severity={mistake.severity} />}
          />
        ))}
      </ComposedChart>
      <CurrentMarker
        fraction={last > 0 ? position / last : 0}
        axis={axis}
        plotHeight={plotHeight}
      />
    </div>
  );
}
