import type { CSSProperties, ReactNode } from "react";
import { Chessboard, defaultArrowOptions } from "react-chessboard";
import { cn } from "@/lib/utils";
import { MARK_STYLES, type Marks } from "./marks";
import type { BoardView, KeyKind, Squares } from "./position";
import { FlagStamp } from "./FlagStamp";
import { SquareLayer } from "./SquareLayer";
import type { Drag } from "./useDragGesture";
import { useReducedMotion } from "./useReducedMotion";

const ARROW_OPACITY = 1;
const PIECE_SLIDE_MS = 280;
const PLAYED_SQUARE = { backgroundColor: "var(--last-move)" };
const BETTER_ARROW = "var(--arrow-better)";
const HUMAN_ARROW = "var(--arrow-goal)";
const ARROW_OPTIONS = { ...defaultArrowOptions, opacity: ARROW_OPACITY };
const SQUARE_OPTIONS = {
  lightSquareStyle: { backgroundColor: "var(--sq-light)" },
  darkSquareStyle: { backgroundColor: "var(--sq-dark)" },
  lightSquareNotationStyle: { color: "var(--sq-coord-on-light)" },
  darkSquareNotationStyle: { color: "var(--sq-coord-on-dark)" },
  alphaNotationStyle: { fontWeight: 600 },
  numericNotationStyle: { fontWeight: 600 },
};

const arrow = ({ from, to }: Squares, color: string) => ({
  startSquare: from,
  endSquare: to,
  color,
});

function squareStyles(played: Squares | null, marks: Marks) {
  const styles: Record<string, CSSProperties> = {};
  for (const square of played ? [played.from, played.to] : []) {
    styles[square] = PLAYED_SQUARE;
  }
  for (const [square, mark] of Object.entries(marks)) {
    styles[square] = { ...styles[square], ...MARK_STYLES[mark] };
  }
  return styles;
}

function ArrowSwatch({ className }: { className: string }) {
  return (
    <svg
      viewBox="0 0 36 12"
      className={`h-5 w-11 flex-none border border-border bg-sq-light p-1 ${className}`}
    >
      <line
        x1="2"
        y1="6"
        x2="25"
        y2="6"
        strokeWidth="3.5"
        strokeLinecap="round"
      />
      <polygon points="34,6 24,0.5 24,11.5" stroke="none" />
    </svg>
  );
}

function KeyRow({ swatch, children }: { swatch: ReactNode; children: string }) {
  return (
    <div className="flex items-center gap-3">
      {swatch}
      {children}
    </div>
  );
}

const ALL_ROWS: readonly KeyKind[] = ["better", "goal", "played"];
const NO_MARKS: Marks = {};

export function BoardKey({
  rows,
  className,
}: {
  rows: readonly KeyKind[];
  className?: string;
}) {
  if (rows.length === 0) return null;
  return (
    <div aria-hidden="true" className={cn("grid gap-2 text-sm", className)}>
      {rows.includes("better") && (
        <KeyRow
          swatch={
            <ArrowSwatch className="fill-arrow-better stroke-arrow-better" />
          }
        >
          Better move
        </KeyRow>
      )}
      {rows.includes("goal") && (
        <KeyRow
          swatch={<ArrowSwatch className="fill-arrow-goal stroke-arrow-goal" />}
        >
          Players near your goal
        </KeyRow>
      )}
      {rows.includes("played") && (
        <KeyRow
          swatch={
            <span className="grid h-5 w-11 flex-none place-items-center border border-border bg-sq-light">
              <span className="size-3.5 bg-last-move-key" />
            </span>
          }
        >
          The move you played
        </KeyRow>
      )}
    </div>
  );
}

export function Board({
  view,
  label,
  caption,
  orientation,
  keyRows = ALL_ROWS,
  onSquare,
  drag,
  animated = true,
  marks = NO_MARKS,
}: {
  view: BoardView;
  label: string;
  caption: string;
  orientation: "white" | "black";
  keyRows?: readonly KeyKind[];
  onSquare?: (square: string) => void;
  drag?: Drag;
  animated?: boolean;
  marks?: Marks;
}) {
  const reducedMotion = useReducedMotion();
  const { played, better, human, flag } = view;

  return (
    <div className="grid gap-3">
      <div
        role="img"
        aria-label={label}
        className="board-plate relative overflow-hidden rounded-board border-2 border-board-frame"
      >
        <div inert>
          <Chessboard
            options={{
              ...SQUARE_OPTIONS,
              position: view.fen,
              boardOrientation: orientation,
              allowDragging: false,
              showAnimations: animated && !reducedMotion,
              animationDurationInMs: PIECE_SLIDE_MS,
              arrowOptions: ARROW_OPTIONS,
              squareStyles: squareStyles(played, marks),
              arrows: [
                ...(human ? [arrow(human, HUMAN_ARROW)] : []),
                ...(better ? [arrow(better, BETTER_ARROW)] : []),
              ],
            }}
          />
          {played && flag && (
            <FlagStamp
              square={played.to}
              severity={flag}
              orientation={orientation}
            />
          )}
        </div>
        {onSquare && (
          <SquareLayer
            orientation={orientation}
            onSquare={onSquare}
            drag={drag}
          />
        )}
      </div>
      {caption && (
        <p
          aria-hidden="true"
          className="border-t border-current pt-2 text-sm leading-snug"
        >
          {caption}
        </p>
      )}
      <BoardKey rows={keyRows} />
    </div>
  );
}
