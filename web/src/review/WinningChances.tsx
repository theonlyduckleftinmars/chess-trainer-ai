import {
  Line,
  LineChart,
  ReferenceDot,
  ReferenceLine,
  XAxis,
  YAxis,
} from "recharts";
import type { FlaggedMove } from "@/lib/endpoints";
import { graphLabel, moveNumber } from "./labels";
import { positionBefore } from "./position";

const TICK_EVERY = 20;
const MARGIN = { top: 8, right: 12, bottom: 0, left: 0 };
const AXIS_WIDTH = 44;
const TICK_SIZE = 12;
const AXIS = {
  stroke: "var(--input)",
  tick: { fontSize: TICK_SIZE, fill: "var(--muted-foreground)" },
};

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
      onClick={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        onSelect(positionAt(event.clientX - box.left, box.width, last));
      }}
    >
      <LineChart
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
        <ReferenceLine y={50} stroke="currentColor" strokeOpacity={0.4} />
        <Line
          dataKey="chance"
          dot={false}
          activeDot={false}
          isAnimationActive={false}
          stroke="currentColor"
          strokeWidth={2}
        />
        {mistakes.map((mistake) => (
          <ReferenceDot
            key={mistake.half_move}
            x={positionBefore(mistake)}
            y={chances[positionBefore(mistake)]}
            r={5}
            fill="var(--destructive)"
            stroke="none"
          />
        ))}
        <ReferenceLine x={position} stroke="currentColor" strokeWidth={2} />
      </LineChart>
    </div>
  );
}
