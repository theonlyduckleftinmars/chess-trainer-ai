import type { Severity } from "@/lib/vocab";
import { severityMark } from "./labels";

const FILES = "abcdefgh";

const STAMP_FILL: Record<Severity, string> = {
  blunder: "fill-stamp-blunder",
  mistake: "fill-stamp-mistake",
  inaccuracy: "fill-stamp-inaccuracy",
};

const STAMP_INK: Record<Severity, string> = {
  blunder: "fill-stamp-ink",
  mistake: "fill-stamp-ink",
  inaccuracy: "fill-stamp-inaccuracy-ink",
};

function cellOf(square: string, orientation: "white" | "black") {
  const file = FILES.indexOf(square[0]) + 1;
  const rank = Number(square[1]);
  return orientation === "white"
    ? { column: file, row: 9 - rank }
    : { column: 9 - file, row: rank };
}

export function FlagStamp({
  square,
  severity,
  orientation,
}: {
  square: string;
  severity: Severity;
  orientation: "white" | "black";
}) {
  const { column, row } = cellOf(square, orientation);

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 grid grid-cols-8 grid-rows-8"
    >
      <div
        data-stamp-square={square}
        style={{ gridColumn: column, gridRow: row }}
        className="relative"
      >
        <svg
          viewBox="-27 -27 54 54"
          data-stamp={severity}
          className="absolute -top-[11%] left-[57%] w-[54%] overflow-visible"
        >
          <circle
            r="25"
            strokeWidth="4"
            className={`${STAMP_FILL[severity]} stroke-stamp-ring`}
          />
          <text
            y="9"
            textAnchor="middle"
            fontSize="25"
            letterSpacing="-1"
            className={`${STAMP_INK[severity]} font-sans font-semibold`}
          >
            {severityMark[severity]}
          </text>
        </svg>
      </div>
    </div>
  );
}
