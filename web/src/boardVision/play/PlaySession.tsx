import type { ReactNode } from "react";
import { mono, Mono } from "@/components/Mono";
import { APP_NAME } from "@/lib/appName";
import { cn } from "@/lib/utils";
import { useReducedMotion } from "@/review/useReducedMotion";
import { SESSION_SIZE, type Side } from "../mastery";
import type { BoardArrow } from "../session/BoardArrows";
import { centreOf } from "../session/boardGeometry";
import { SessionBoard, type Marks } from "../session/SessionBoard";
import { SessionFrame } from "../session/SessionFrame";
import { SessionHud } from "../session/SessionHud";
import type { LineMove } from "./lines";
import { PlayPiece, type Slide } from "./PlayPiece";
import { shownCount, type PlayState } from "./playState";
import { describeSquare, type Pieces } from "./position";
import { usePlaySession } from "./usePlaySession";

const TITLE = "Play the move";
const NOTE =
  "Click your piece, then its square. Arrow keys and Enter work too.";

const colour = (side: Side) => (side === "white" ? "White" : "Black");

function slideOf(move: LineMove, side: Side): Slide {
  const [ax, ay] = centreOf(move.from, side);
  const [bx, by] = centreOf(move.to, side);
  return [ax - bx, ay - by];
}

function drawPieces(
  frame: Pieces,
  last: LineMove | null,
  ply: number,
  side: Side,
  still: boolean,
): Record<string, ReactNode> {
  return Object.fromEntries(
    Object.entries(frame).map(([square, code]) => {
      const slides = !still && last?.to === square;
      return [
        square,
        <PlayPiece
          key={slides ? `moved-${ply}` : code}
          code={code}
          slide={slides ? slideOf(last, side) : undefined}
        />,
      ];
    }),
  );
}

function marksOf(last: LineMove | null, selected: string | null): Marks {
  if (!last) return {};
  return Object.fromEntries(
    [last.from, last.to]
      .filter((square) => square !== selected)
      .map((square) => [square, "right"] as const),
  );
}

function arrowsOf(state: PlayState): readonly BoardArrow[] {
  const { attempt, line, ply } = state;
  if (state.phase !== "miss" || !attempt) return [];
  const { from, to } = line.moves[ply]!;
  return [
    { ...attempt, tone: "try" },
    { from, to, tone: "answer" },
  ];
}

function Ask({ state }: { state: PlayState }) {
  const { asked, line } = state;
  const san = asked === null ? "…" : line.moves[asked]!.san;
  return (
    <p
      data-testid="prompt"
      className={cn(
        mono,
        "mt-1.5 text-[6rem] leading-none font-medium tracking-[-0.05em] max-sm:mt-0.5 max-sm:text-[3.25rem]",
      )}
    >
      {san}
    </p>
  );
}

function Context({ state }: { state: PlayState }) {
  const { asked, line, side } = state;
  return (
    <p
      data-testid="prompt-line"
      className="text-small text-muted max-sm:order-first max-sm:min-h-[2.275rem] max-sm:leading-[1.3] sm:-mt-1.5"
    >
      {asked === null ? (
        `${line.name}, as ${colour(side)}. White moves first.`
      ) : (
        <>
          {line.name}, move <Mono>{Math.floor(asked / 2) + 1}</Mono>, as{" "}
          {colour(side)}
        </>
      )}
    </p>
  );
}

export function PlaySession() {
  const reduced = useReducedMotion();
  const { state, frame, pick, end } = usePlaySession();
  const { ply, side, selected } = state;
  const last = ply > 0 ? state.line.moves[ply - 1]! : null;

  return (
    <SessionFrame
      title={TITLE}
      documentTitle={`${TITLE}, openings | ${APP_NAME}`}
      meta={`Openings, both sides. ${SESSION_SIZE} moves, no clock.`}
      hud={
        <SessionHud
          label={<span className="max-sm:sr-only">Play</span>}
          at={shownCount(state)}
          total={SESSION_SIZE}
          feedback={state.feedback}
          say={state.say}
          context={<Context state={state} />}
        >
          <Ask state={state} />
        </SessionHud>
      }
      board={
        <div>
          <SessionBoard
            side={side}
            label={`Board seen from ${colour(side)}'s side, no coordinates. Arrow keys move between squares, Enter picks.`}
            pieces={drawPieces(frame, last, ply, side, reduced)}
            marks={marksOf(last, selected)}
            selected={selected}
            arrows={arrowsOf(state)}
            squareLabel={(square) =>
              describeSquare(frame[square], selected === square)
            }
            onPick={pick}
          />
          <p className="mt-3 text-small text-muted">{NOTE}</p>
        </div>
      }
      onEnd={end}
    />
  );
}
