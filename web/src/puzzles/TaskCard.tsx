import type { ReactNode } from "react";
import { Card } from "@/components/Card";
import { SeverityMark } from "@/components/SeverityMark";
import { cn } from "@/lib/utils";
import type { Puzzle } from "@/lib/puzzles";
import { colorNames } from "@/lib/vocab";
import { severityName } from "@/review/labels";
import { phaseNames } from "@/weaknesses/labels";
import { originText } from "./words";

function Chip({ children }: { children: ReactNode }) {
  return (
    <li className="inline-flex min-h-7 items-center rounded-full border border-line px-3 text-small">
      {children}
    </li>
  );
}

export function TaskCard({
  puzzle,
  className,
}: {
  puzzle: Puzzle;
  className?: string;
}) {
  return (
    <Card
      as="section"
      aria-labelledby="puzzle-task"
      className={cn("grid gap-2 p-3 sm:p-4 lg:p-6", className)}
    >
      <ul aria-label="About this puzzle" className="flex flex-wrap gap-2">
        <Chip>
          <SeverityMark
            severity={puzzle.severity}
            word={`${severityName(puzzle.severity)} in your game`}
            className="font-medium"
          />
        </Chip>
        <Chip>{phaseNames[puzzle.phase]}</Chip>
        <Chip>{puzzle.repeat ? "To repeat" : "New puzzle"}</Chip>
      </ul>
      <h2
        id="puzzle-task"
        className="text-card-title text-balance sm:text-title lg:text-[1.75rem]"
      >
        {`${colorNames[puzzle.your_color]} to play. Find a better move.`}
      </h2>
      <p className="text-small text-muted">{originText(puzzle)}</p>
    </Card>
  );
}
