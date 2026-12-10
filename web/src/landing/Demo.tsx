import { lazy, Suspense, useId, useState } from "react";
import { cn } from "@/lib/utils";
import { BoardBoundary } from "./BoardBoundary";
import {
  DEMO_CAPTION,
  DEMO_GOALS,
  DEMO_MOVES,
  type DemoGoal,
} from "./demoMoves";

const DemoBoard = lazy(() => import("./DemoBoard"));

const DEFAULT_GOAL: DemoGoal = 1500;

const segment = cn(
  "grid min-h-11 cursor-pointer place-items-center rounded-[3px] border border-primary-foreground/60 text-lg font-bold transition-colors",
  "not-peer-checked:hover:bg-primary-foreground/12 peer-checked:bg-primary-foreground peer-checked:text-primary",
  "peer-focus-visible:ring-[3px] peer-focus-visible:ring-primary-foreground peer-focus-visible:ring-offset-2 peer-focus-visible:ring-offset-primary",
);

function BoardPlaceholder({ failed = false }: { failed?: boolean }) {
  return (
    <div className="grid gap-3">
      <div className="grid aspect-square place-items-center border-2 border-board-frame bg-sq-light p-6 text-center text-board-frame">
        {failed && <p>The board did not load.</p>}
      </div>
      <p
        aria-hidden="true"
        className="border-t border-current pt-2 text-sm leading-snug"
      >
        {DEMO_CAPTION}
      </p>
    </div>
  );
}

function Answer({ goal, fade }: { goal: DemoGoal; fade: boolean }) {
  const [top, ...rest] = DEMO_MOVES[goal];
  const others = rest.filter((move) => move.pct > 0);

  return (
    <p
      key={goal}
      className={cn("text-lg leading-snug", fade && "motion-safe:animate-fade")}
    >
      Players near {goal} most often play{" "}
      <strong className="my-1 block text-5xl leading-none font-extrabold tracking-[-0.01em] font-stretch-[112%] sm:text-[4rem]">
        {top.san}
      </strong>{" "}
      <span className="font-bold">({top.pct}%)</span>.
      {others.length > 0 &&
        ` Also ${others.map((move) => `${move.san} (${move.pct}%)`).join(", ")}.`}
    </p>
  );
}

export function Demo({ className }: { className?: string }) {
  const [goal, setGoal] = useState<DemoGoal>(DEFAULT_GOAL);
  const [picked, setPicked] = useState(false);
  const name = useId();

  return (
    <div
      className={cn(
        "grid gap-6 sm:grid-cols-[minmax(0,24rem)_minmax(0,1fr)] sm:items-start",
        className,
      )}
    >
      <BoardBoundary fallback={<BoardPlaceholder failed />}>
        <Suspense fallback={<BoardPlaceholder />}>
          <DemoBoard goal={goal} />
        </Suspense>
      </BoardBoundary>
      <div className="grid gap-4 border-t-2 border-primary-foreground pt-4">
        <fieldset className="grid gap-2">
          <legend className="mb-2 text-sm font-semibold">Pick a goal</legend>
          <div className="grid grid-cols-3 gap-2">
            {DEMO_GOALS.map((option) => (
              <div key={option} className="grid">
                <input
                  type="radio"
                  name={name}
                  id={`${name}-${option}`}
                  className="peer sr-only"
                  checked={goal === option}
                  onChange={() => {
                    setGoal(option);
                    setPicked(true);
                  }}
                />
                <label htmlFor={`${name}-${option}`} className={segment}>
                  {option}
                </label>
              </div>
            ))}
          </div>
        </fieldset>
        <div aria-live="polite">
          <Answer goal={goal} fade={picked} />
        </div>
        <p className="text-sm text-on-spot-2">
          The arrow shows the likeliest move. Real Maia-2 output for chess.com
          blitz goals.
        </p>
      </div>
    </div>
  );
}
