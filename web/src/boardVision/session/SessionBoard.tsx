import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import type { Side } from "../mastery";
import { BoardArrows, type BoardArrow } from "./BoardArrows";
import { isDark, squareAt } from "./boardGeometry";

export type SquareMark = "target" | "flash" | "wrong" | "right";
export type Marks = Readonly<Record<string, SquareMark>>;

const NO_MARKS: Marks = {};
const START_CURSOR = 52;
const SQUARE_COUNT = 64;
const ARROW_STEPS: Readonly<Record<string, number>> = {
  ArrowUp: -8,
  ArrowDown: 8,
  ArrowLeft: -1,
  ArrowRight: 1,
};

const square = cn(
  "relative m-0 block min-h-0 min-w-0 touch-manipulation rounded-none border-0 p-0 [-webkit-tap-highlight-color:transparent]",
  "before:absolute before:inset-0 before:transition-colors before:duration-120 motion-reduce:before:transition-none",
  "data-[mark=target]:before:bg-board-target",
  "data-[mark=wrong]:before:bg-board-wrong data-[mark=right]:before:bg-last-move",
  "data-[mark=selected]:before:bg-board-selected data-[mark=selected]:before:shadow-[inset_0_0_0_3px_var(--board-selected-ring)]",
);

const pressable = cn(
  "cursor-pointer outline-none hover:not-data-[mark]:before:bg-board-hover",
  "focus-visible:after:absolute focus-visible:after:inset-0 focus-visible:after:z-3",
  "focus-visible:after:shadow-[inset_0_0_0_3px_var(--board-cobalt),inset_0_0_0_5px_var(--board-label)]",
);

export type SessionBoardProps = {
  side: Side;
  label: string;
  marks?: Marks;
  onPick?: (square: string) => void;
  squareLabel?: (square: string) => string;
  pieces?: Readonly<Record<string, ReactNode>>;
  selected?: string | null;
  arrows?: readonly BoardArrow[];
};

function Drawn({ children }: { children: ReactNode }) {
  return (
    <span
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-1 grid"
    >
      {children}
    </span>
  );
}

export function SessionBoard({
  side,
  label,
  marks = NO_MARKS,
  onPick,
  squareLabel = () => "Square",
  pieces,
  selected,
  arrows,
}: SessionBoardProps) {
  const interactive = onPick !== undefined;
  const [cursor, setCursor] = useState(START_CURSOR);
  const grid = useRef<HTMLDivElement>(null);

  function steer(event: KeyboardEvent<HTMLElement>, index: number) {
    const step = ARROW_STEPS[event.key];
    if (step === undefined) return;
    event.preventDefault();
    const target = index + step;
    const column = index & 7;
    const off =
      target < 0 ||
      target >= SQUARE_COUNT ||
      (step === 1 && column === 7) ||
      (step === -1 && column === 0);
    if (off) return;
    setCursor(target);
    (grid.current?.children[target] as HTMLElement | undefined)?.focus();
  }

  return (
    <div className="relative aspect-square w-full overflow-hidden rounded-board border-2 border-board-frame bg-square-light max-sm:-mx-4 max-sm:w-[calc(100%+2rem)]">
      <div
        ref={grid}
        role={interactive ? "group" : "img"}
        aria-label={label}
        className="grid size-full grid-cols-8 grid-rows-8"
      >
        {Array.from({ length: SQUARE_COUNT }, (_, index) => {
          const name = squareAt(index, side);
          const mark = marks[name] ?? (selected === name ? "selected" : null);
          const classes = cn(
            square,
            isDark(name) ? "bg-square-dark" : "bg-square-light",
            interactive && pressable,
          );
          const content = (
            <>
              {pieces?.[name] && <Drawn>{pieces[name]}</Drawn>}
              {mark === "flash" && (
                <span
                  aria-hidden="true"
                  className="absolute inset-0 z-2 grid place-items-center bg-board-target font-mono text-[clamp(0.9375rem,2.4vw,1.5rem)] leading-none font-medium tracking-[-0.02em] text-board-label"
                >
                  {name}
                </span>
              )}
            </>
          );
          return interactive ? (
            <button
              key={index}
              type="button"
              data-square={name}
              data-mark={mark ?? undefined}
              tabIndex={index === cursor ? 0 : -1}
              aria-label={squareLabel(name)}
              className={classes}
              onClick={() => {
                setCursor(index);
                onPick(name);
              }}
              onKeyDown={(event) => steer(event, index)}
            >
              {content}
            </button>
          ) : (
            <div
              key={index}
              data-square={name}
              data-mark={mark ?? undefined}
              className={classes}
            >
              {content}
            </div>
          );
        })}
      </div>
      {arrows && arrows.length > 0 && (
        <BoardArrows arrows={arrows} side={side} />
      )}
    </div>
  );
}
