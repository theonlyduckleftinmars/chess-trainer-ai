import { Link } from "@tanstack/react-router";
import { Card, CardInset } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { STATE_NAMES, StateChip } from "./Glyphs";
import { MasteryMap } from "./MasteryMap";
import {
  dueItems,
  KINDS,
  SESSION_SIZE,
  STATES,
  tally,
  type MasteryState,
  type Progress,
  type Step,
  type Table,
} from "./mastery";

const KIND_EXAMPLES: Readonly<Record<string, string>> = {
  pawn: "e4, e5, c3, d4",
  piece: "Nf3, Nc6, Bc4, Bc5",
  capture: "exd4, exd5, Qxd5, cxd4",
  castle: "O-O",
  check: "Bb5+, Bxd7+",
};
const KIND_LABELS = Object.fromEntries(
  KINDS.map((kind) => [kind.id, kind.label]),
);

const row = "border-b border-line first:border-t";

function Key({ counts }: { counts: Record<MasteryState, number> }) {
  return (
    <ul
      aria-label="Key"
      className="grid grid-cols-1 max-sm:grid-cols-2 max-sm:gap-x-5"
    >
      {STATES.map((state) => (
        <li
          key={state}
          className={`${row} grid min-h-11 grid-cols-[1.75rem_minmax(0,1fr)_auto] items-center gap-3 max-sm:nth-2:border-t`}
        >
          <StateChip state={state} />
          <span>{STATE_NAMES[state]}</span>
          <Mono>{counts[state]}</Mono>
        </li>
      ))}
    </ul>
  );
}

function Kinds({ table }: { table: Table }) {
  return (
    <ul aria-label="Kinds of move">
      {KINDS.map((kind) => {
        const state = table[kind.id]?.state ?? "new";
        return (
          <li
            key={kind.id}
            className={`${row} grid grid-cols-[1.75rem_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5 py-3`}
          >
            <StateChip state={state} />
            <div>
              <p className="font-medium">{kind.label}</p>
              <Mono className="text-small text-muted">
                {KIND_EXAMPLES[kind.id]}
              </Mono>
            </div>
            <span className="text-small">{STATE_NAMES[state]}</span>
          </li>
        );
      })}
    </ul>
  );
}

function Due({ items, isPlay }: { items: readonly string[]; isPlay: boolean }) {
  const [one, many] = isPlay ? ["kind", "kinds"] : ["square", "squares"];
  if (items.length === 0) {
    return (
      <CardInset className="px-4 py-3">
        <p className="font-medium">Nothing due for review yet.</p>
        <p className="mt-0.5 text-small text-muted">
          Known {many} come back for review the day after you get them.
        </p>
      </CardInset>
    );
  }
  return (
    <CardInset className="px-4 py-3">
      <p className="font-medium">
        Due for review: {items.length} {items.length === 1 ? one : many}
      </p>
      <Mono className="mt-0.5 block text-small text-muted">
        {(isPlay ? items.map((kind) => KIND_LABELS[kind]) : items).join(", ")}
      </Mono>
    </CardInset>
  );
}

export function StepCard({
  progress,
  step,
  number,
  today,
}: {
  progress: Progress;
  step: Step;
  number: number;
  today: number;
}) {
  const table = progress.steps[step.id];
  const isPlay = step.id === "play";
  const counts = tally(table);
  const total = Object.keys(table).length;
  const noun = isPlay ? "kinds" : "squares";

  return (
    <Card
      as="section"
      aria-labelledby="board-vision-step"
      className="grid gap-6 max-sm:gap-5 lg:col-span-7"
    >
      <div>
        <p className="text-small font-medium text-muted">Step {number} of 5</p>
        <h2
          id="board-vision-step"
          className="mt-1 text-title text-balance lg:text-[1.75rem]"
        >
          {step.title}, {isPlay ? "openings" : step.sub}
        </h2>
      </div>
      <div className="grid gap-2.5">
        <p>
          <Mono className="text-[1.25rem] font-medium">{counts.mastered}</Mono>{" "}
          of <Mono>{total}</Mono> {noun} mastered
        </p>
        <div
          aria-hidden="true"
          className="h-1.5 overflow-hidden rounded-full bg-line"
        >
          <div
            className="h-full rounded-full bg-ink"
            style={{ width: `${(counts.mastered / total) * 100}%` }}
          />
        </div>
      </div>
      {isPlay ? (
        <div>
          <Kinds table={table} />
          <p className="mt-3 text-small text-muted">
            A kind of move is mastered after 3 quick right answers in a row, on
            2 different days.
          </p>
        </div>
      ) : (
        <div className="grid items-start gap-x-8 gap-y-5 sm:grid-cols-[minmax(0,18.75rem)_minmax(0,1fr)]">
          <MasteryMap table={table} side={step.side ?? "white"} />
          <div>
            <Key counts={counts} />
            <p className="mt-3 text-small text-muted">
              A square is mastered after 3 quick right answers in a row, on 2
              different days.
            </p>
          </div>
        </div>
      )}
      <Due items={dueItems(progress, step.id, today)} isPlay={isPlay} />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button asChild>
          <Link to="/board-vision/session/$step" params={{ step: step.id }}>
            Start session
            <ArrowGlyph />
          </Link>
        </Button>
        <p className="text-small text-muted">
          {SESSION_SIZE} {isPlay ? "moves" : "prompts"}. No clock.
        </p>
      </div>
    </Card>
  );
}
