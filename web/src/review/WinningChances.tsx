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
    <div role="img" aria-label={graphLabel(chances, mistakes)}>
      <LineChart
        responsive
        accessibilityLayer={false}
        data={data}
        style={{ width: "100%", height: "10rem" }}
        margin={{ top: 8, right: 12, bottom: 0, left: 0 }}
        onClick={(state) => {
          const index = Number(state.activeIndex);
          if (Number.isInteger(index) && index >= 0 && index <= last) {
            onSelect(index);
          }
        }}
      >
        <XAxis
          dataKey="position"
          type="number"
          domain={[0, last]}
          ticks={ticks(last)}
          tickFormatter={(index: number) => String(moveNumber(index))}
        />
        <YAxis
          domain={[0, 100]}
          ticks={[0, 50, 100]}
          tickFormatter={(chance: number) => `${chance}%`}
          width={44}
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
