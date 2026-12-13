import { useId } from "react";
import { mono } from "@/components/Mono";
import { sectionTitle } from "@/components/printStyles";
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
import { per100, phaseNames, totalOf } from "./labels";
import { PracticeLink } from "./PracticeLink";

const wrapped = "whitespace-normal";
const figure = cn(wrapped, "text-right");
const absent = "text-muted-foreground";
const rowHead = "h-11 align-middle whitespace-normal text-ink";

export function PhaseTable({ rows }: { rows: Weaknesses["phases"] }) {
  const headingId = useId();

  return (
    <section className="grid min-w-0 gap-3">
      <h2 id={headingId} className={sectionTitle}>
        By phase
      </h2>
      <Table aria-labelledby={headingId} className="tabular-nums">
        <TableHeader>
          <TableRow>
            <TableHead className={wrapped}>Phase</TableHead>
            <TableHead className={figure}>Your moves</TableHead>
            <TableHead className={wrapped}>Mistakes found</TableHead>
            <TableHead className={figure}>Per 100 moves</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => {
            const rate = per100(row.flagged, row.your_moves);
            return (
              <TableRow key={row.phase}>
                <TableHead scope="row" className={rowHead}>
                  {phaseNames[row.phase]}
                </TableHead>
                <TableCell className={cn(figure, mono)}>
                  {row.your_moves}
                </TableCell>
                <TableCell className={wrapped}>
                  {totalOf(row.flagged) === 0 ? (
                    <span className={absent}>None</span>
                  ) : (
                    <>
                      <Counts counts={row.flagged} dense />
                      <PracticeLink
                        filter={{ phase: row.phase }}
                        row={phaseNames[row.phase]}
                      />
                    </>
                  )}
                </TableCell>
                <TableCell
                  className={cn(figure, rate === null ? absent : mono)}
                >
                  {rate ?? "n/a"}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      <p className="max-w-[65ch] text-sm text-muted-foreground">
        The opening is each side&apos;s first 10 moves. An endgame starts when
        six or fewer queens, rooks, bishops and knights are left. Everything
        else is the middlegame.
      </p>
    </section>
  );
}
