import { Link } from "@tanstack/react-router";
import { Card } from "@/components/Card";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const CELL = 22;
const MINI = CELL * 3;
const DARK_CELLS = [
  [1, 0],
  [0, 1],
  [2, 1],
  [1, 2],
] as const;
const ALL_CELLS = [0, 1, 2].flatMap((row) =>
  [0, 1, 2].map((column) => [column, row] as const),
);

function MasteredArt() {
  return (
    <span
      aria-hidden="true"
      className="row-span-3 block size-14 overflow-hidden rounded-board border border-board-frame"
    >
      <svg viewBox={`0 0 ${MINI} ${MINI}`} className="size-full">
        <rect width={MINI} height={MINI} className="fill-square-light" />
        {DARK_CELLS.map(([column, row]) => (
          <rect
            key={`${column}${row}`}
            x={column * CELL}
            y={row * CELL}
            width={CELL}
            height={CELL}
            className="fill-square-dark"
          />
        ))}
        {ALL_CELLS.map(([column, row]) => (
          <circle
            key={`${column}${row}`}
            cx={column * CELL + CELL / 2}
            cy={row * CELL + CELL / 2}
            r={3.575}
            className="fill-board-ink"
          />
        ))}
      </svg>
    </span>
  );
}

export function checkLine(daysLeft: number) {
  if (daysLeft <= 0) {
    return "Your 2-minute check is due. Any square you've forgotten goes back into practice.";
  }
  const when =
    daysLeft >= 14
      ? `about ${Math.round(daysLeft / 7)} weeks`
      : `${daysLeft} ${daysLeft === 1 ? "day" : "days"}`;
  return `Next check in ${when}. It takes 2 minutes, and any square you've forgotten goes back into practice.`;
}

export function MasteredCard({ daysToCheck }: { daysToCheck: number }) {
  const due = daysToCheck <= 0;
  return (
    <Card
      as="section"
      aria-labelledby="board-vision-mastered"
      className="grid max-w-[35rem] grid-cols-[3.5rem_minmax(0,1fr)] gap-x-5 gap-y-1"
    >
      <MasteredArt />
      <h2
        id="board-vision-mastered"
        className="text-card-title lg:text-[1.25rem]"
      >
        Board vision mastered
      </h2>
      <p>All 64 squares from both sides, and every kind of opening move.</p>
      <p className="text-small text-muted">{checkLine(daysToCheck)}</p>
      <div className="col-start-2 mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
        {due && (
          <Button asChild>
            <Link to="/board-vision/session/$step" params={{ step: "check" }}>
              Start the check
              <ArrowGlyph />
            </Link>
          </Button>
        )}
        <Button asChild variant="secondary" className={cn(!due && "-ml-2")}>
          <Link to="/board-vision/session/$step" params={{ step: "mix" }}>
            Practise anyway
            <ArrowGlyph />
          </Link>
        </Button>
      </div>
    </Card>
  );
}
