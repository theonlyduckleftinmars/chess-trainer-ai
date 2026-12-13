import { Link } from "@tanstack/react-router";
import { useId } from "react";
import { rowLink, sectionTitle } from "@/components/printStyles";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Counts } from "@/games/Counts";
import type { Weaknesses } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { moveNumber } from "@/review/labels";
import { goalParts, totalOf, typeNames } from "./labels";
import { PracticeLink } from "./PracticeLink";

const wrapped = "whitespace-normal";
const topCell = cn(wrapped, "py-1 align-top");
const firstLine = "flex min-h-11 items-center";

export function TypeTable({
  rows,
  hasGoal,
}: {
  rows: Weaknesses["types"];
  hasGoal: boolean;
}) {
  const headingId = useId();

  return (
    <section className="grid min-w-0 gap-3">
      <h2 id={headingId} className={sectionTitle}>
        By type
      </h2>
      <Table aria-labelledby={headingId} className="tabular-nums">
        <TableHeader>
          <TableRow>
            <TableHead className={wrapped}>Type</TableHead>
            <TableHead className={wrapped}>Mistakes found</TableHead>
            {hasGoal && <TableHead className={wrapped}>At your goal</TableHead>}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.type}>
              <TableCell className={topCell}>
                <span className={cn(firstLine, "font-[650]")}>
                  {typeNames[row.type]}
                </span>
                <ul aria-label="Examples" className="flex flex-wrap gap-x-4">
                  {row.examples.map((example) => (
                    <li key={`${example.game_id}-${example.half_move}`}>
                      <Link
                        to="/games/$gameId"
                        params={{ gameId: example.game_id }}
                        className={cn(
                          rowLink,
                          "whitespace-nowrap max-md:text-sm",
                        )}
                      >
                        Move {moveNumber(example.half_move)}
                      </Link>
                    </li>
                  ))}
                </ul>
              </TableCell>
              <TableCell className={topCell}>
                <div className={firstLine}>
                  <Counts counts={row.flagged} dense />
                </div>
                {totalOf(row.flagged) > 0 && (
                  <PracticeLink
                    filter={{ type: row.type }}
                    row={typeNames[row.type]}
                  />
                )}
              </TableCell>
              {hasGoal && (
                <TableCell className={topCell}>
                  <ul className="grid gap-y-1">
                    {goalParts(row).map(({ word, count }) => (
                      <li
                        key={word}
                        className={cn(
                          "flex min-h-6 items-center",
                          word === "rare"
                            ? "font-semibold"
                            : "text-muted-foreground",
                        )}
                      >
                        {count} {word}
                      </li>
                    ))}
                  </ul>
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="max-w-[65ch] text-sm text-muted-foreground">
        Each move opens that game&apos;s review.
        {hasGoal &&
          " Rare means players near your goal seldom play that move. Also played means they often do. Unknown means we can't tell from the moves we have."}
      </p>
    </section>
  );
}
