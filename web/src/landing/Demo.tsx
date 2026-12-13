import { lazy, Suspense, useId, useState } from "react";
import { Card } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { cn } from "@/lib/utils";
import { BoardBoundary } from "./BoardBoundary";
import {
  DEMO_CAPTION,
  DEMO_GOALS,
  DEMO_MOVES,
  type DemoGoal,
} from "./demoMoves";
import { CheckerMark, SiteMark } from "./Marks";

const DemoBoard = lazy(() => import("./DemoBoard"));

const DEFAULT_GOAL: DemoGoal = 1500;

const segment = cn(
  "grid min-h-11 cursor-pointer place-items-center rounded-sm border border-line-strong bg-paper text-base text-muted transition-colors duration-150",
  "peer-checked:border-ink peer-checked:text-ink peer-checked:inset-ring-1 peer-checked:inset-ring-ink",
  "peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2",
);

function BoardPlaceholder({ failed = false }: { failed?: boolean }) {
  return (
    <div className="grid gap-3">
      <div className="grid aspect-square place-items-center rounded-board border-2 border-board-frame bg-sq-light p-6 text-center text-board-frame">
        {failed && <p>The board did not load.</p>}
      </div>
      <p
        aria-hidden="true"
        className="border-t border-current pt-2 text-small leading-snug"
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
      className={cn("text-body", fade && "motion-safe:animate-fade")}
    >
      Players near {goal} most often play{" "}
      <Mono className="my-1 block text-4xl leading-none font-medium tracking-[-0.04em] sm:text-5xl">
        {top.san}
      </Mono>{" "}
      <Mono className="font-medium">({top.pct}%)</Mono>.
      {others.length > 0 &&
        ` Also ${others.map((move) => `${move.san} (${move.pct}%)`).join(", ")}.`}
    </p>
  );
}

function WindowBar() {
  return (
    <div className="flex h-11 items-center gap-2.5 overflow-hidden border-b border-line bg-ground px-3.5 text-small whitespace-nowrap text-muted">
      <CheckerMark className="size-3.5 border-[1.2px] text-ink" />
      <span>
        Example position / <b className="font-medium text-ink">Move 9</b>
      </span>
      <span className="ml-auto inline-flex items-center gap-1.5 max-[420px]:hidden">
        <SiteMark site="chesscom" className="size-3.5" />
        chess.com Blitz
      </span>
    </div>
  );
}

export function Demo({ className }: { className?: string }) {
  const [goal, setGoal] = useState<DemoGoal>(DEFAULT_GOAL);
  const [picked, setPicked] = useState(false);
  const name = useId();

  return (
    <Card className={cn("overflow-hidden p-0", className)}>
      <WindowBar />
      <div className="grid gap-5 p-4 sm:grid-cols-[minmax(0,57fr)_minmax(0,43fr)] sm:items-start sm:gap-4 sm:p-5">
        <BoardBoundary fallback={<BoardPlaceholder failed />}>
          <Suspense fallback={<BoardPlaceholder />}>
            <DemoBoard goal={goal} />
          </Suspense>
        </BoardBoundary>
        <div className="grid gap-4">
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-label">Pick a goal</legend>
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
                  <label
                    htmlFor={`${name}-${option}`}
                    className={cn(segment, "font-mono tabular-nums")}
                  >
                    {option}
                  </label>
                </div>
              ))}
            </div>
          </fieldset>
          <div aria-live="polite">
            <Answer goal={goal} fade={picked} />
          </div>
          <p className="text-small text-muted">
            The arrow shows the likeliest move. Real Maia-2 output for chess.com
            blitz goals.
          </p>
        </div>
      </div>
    </Card>
  );
}
