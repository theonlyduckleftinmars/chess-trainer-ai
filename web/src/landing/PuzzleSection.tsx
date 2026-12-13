import { Eye, Lightbulb, RefreshCw } from "lucide-react";
import { lazy, Suspense } from "react";
import { Card } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { SeverityMark } from "@/components/SeverityMark";
import { cn } from "@/lib/utils";
import type { Severity } from "@/lib/vocab";
import { BoardBoundary } from "./BoardBoundary";
import { grid12, lead, sandFrame, screen, wrap } from "./styles";

const PuzzleBoard = lazy(() => import("./PuzzleBoard"));

const UP_NEXT: readonly [string, Severity][] = [
  ["Rapid on chess.com, Dec 8", "mistake"],
  ["Blitz on Lichess, Dec 7", "blunder"],
  ["Blitz on Lichess, Dec 6", "inaccuracy"],
];

const fact = "border-b border-line py-3";
const quiet =
  "inline-flex items-center gap-1.5 px-2 text-small font-medium text-ink underline decoration-line-strong underline-offset-4";

function BoardRoom() {
  return (
    <div
      aria-hidden="true"
      className="aspect-square rounded-board border-2 border-board-frame bg-sq-light"
    />
  );
}

function PuzzlePanel() {
  return (
    <Card
      role="group"
      aria-label="A puzzle from a blitz game, marked as missed last time"
      className="grid max-w-[640px] overflow-hidden p-0"
    >
      <div className="flex h-11 items-center gap-2 border-b border-line px-4 text-small">
        <b className="font-medium">Puzzles</b>
        <span className="text-muted">
          · <Mono>2</Mono> to repeat, <Mono>3</Mono> new
        </span>
      </div>
      <div className="grid gap-4 p-4 sm:grid-cols-[minmax(0,42fr)_minmax(0,58fr)] sm:gap-5 lg:grid-cols-[288px_minmax(0,1fr)]">
        <BoardBoundary fallback={<BoardRoom />}>
          <Suspense fallback={<BoardRoom />}>
            <PuzzleBoard />
          </Suspense>
        </BoardBoundary>
        <div className="grid content-start gap-2.5">
          <span className="inline-flex h-7 w-fit items-center gap-1.5 rounded-full border border-line px-3 text-small">
            <RefreshCw aria-hidden="true" className="size-[15px]" />
            Missed last time
          </span>
          <p className="text-card-title">
            Find a better move than the one you played.
          </p>
          <p className="text-small text-muted max-sm:hidden">
            From your blitz game on Lichess, Dec 9. You play White. Your
            opponent just played <Mono>Bd6</Mono>.
          </p>
          <div aria-hidden="true" className="flex gap-2 max-sm:hidden">
            <span className={quiet}>
              <Lightbulb className="size-[15px]" />
              Hint 1
            </span>
            <span className={quiet}>
              <Eye className="size-[15px]" />
              Show the answer
            </span>
          </div>
        </div>
      </div>
      <div className="border-t border-line max-sm:hidden">
        <p className="px-4 pt-3 pb-1 text-small text-muted">Up next</p>
        <ul>
          {UP_NEXT.map(([game, severity]) => (
            <li
              key={game}
              className="flex items-center justify-between gap-4 border-t border-line px-4 py-2 text-small first:border-t-0"
            >
              {game}
              <SeverityMark severity={severity} className="font-normal" />
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}

export function PuzzleSection() {
  return (
    <section
      id="from-your-games"
      aria-labelledby="puzzles-heading"
      className={screen}
    >
      <div className={cn(wrap, grid12, "items-start")}>
        <div className="lg:col-span-5">
          <h2 id="puzzles-heading" className="text-headline text-balance">
            Puzzles from your own games
          </h2>
          <p className={cn(lead, "mt-6")}>
            Every flagged move becomes a puzzle: the position before it, with
            your side to play. Miss one and it comes back sooner.
          </p>
          <ul className="mt-8">
            <li className={fact}>
              From your{" "}
              <SeverityMark
                severity="blunder"
                word="blunders"
                className="font-normal"
              />
              ,{" "}
              <SeverityMark
                severity="mistake"
                word="mistakes"
                className="font-normal"
              />{" "}
              and{" "}
              <SeverityMark
                severity="inaccuracy"
                word="inaccuracies"
                className="font-normal"
              />
            </li>
            <li className={fact}>From your newest reviewed games</li>
            <li className={fact}>Missed ones come back sooner</li>
          </ul>
        </div>
        <div className={cn(sandFrame, "lg:col-span-6 lg:col-start-7")}>
          <PuzzlePanel />
        </div>
      </div>
    </section>
  );
}
