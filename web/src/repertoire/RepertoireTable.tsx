import { Link } from "@tanstack/react-router";
import { useId } from "react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { unit } from "@/games/describe";
import type { RepertoireRow } from "@/lib/endpoints";
import type { RepertoireFilter } from "@/lib/gameFilter";
import { cn } from "@/lib/utils";
import { colorNames, type Color } from "@/lib/vocab";
import { exitMove, percent } from "./format";
import { targetLink } from "./styles";

const NOT_AVAILABLE = "n/a";
const wrapped = "whitespace-normal";
const aligned = "text-right";
const figure = cn(aligned, "max-sm:font-stretch-[68%]");
const absent = "text-muted-foreground";
const columns = [
  "Opening",
  "Games",
  "Win rate",
  "Left named lines first",
  "Average exit move",
];

export function RepertoireTable({
  side,
  rows,
  leftOut,
  filter,
}: {
  side: Color;
  rows: readonly RepertoireRow[];
  leftOut: number;
  filter: RepertoireFilter;
}) {
  const headingId = useId();

  if (rows.length === 0) {
    return (
      <p className="text-muted-foreground">No games as {colorNames[side]}.</p>
    );
  }
  return (
    <section className="grid min-w-0 gap-3">
      <h2
        id={headingId}
        className="flex items-center gap-2 text-[1.375rem] leading-[1.2] font-bold font-stretch-[80%]"
      >
        <span
          aria-hidden="true"
          className={cn(
            "size-4 shrink-0 border-[1.5px] border-current",
            side === "black" && "bg-current",
          )}
        />
        As {colorNames[side]}
      </h2>
      <Table aria-labelledby={headingId} className="tabular-nums">
        <TableHeader>
          <TableRow>
            {columns.map((name, index) => (
              <TableHead
                key={name}
                className={cn(wrapped, index > 0 && aligned)}
              >
                {name}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.opening}>
              <TableCell className={wrapped}>
                <Link
                  to="/games"
                  search={{ opening: row.opening, color: side, ...filter }}
                  className={cn(
                    targetLink,
                    "max-sm:text-sm max-sm:leading-tight max-sm:font-stretch-[90%]",
                  )}
                >
                  {row.opening}
                </Link>
              </TableCell>
              <TableCell className={figure}>{row.games}</TableCell>
              <TableCell className={figure}>
                {percent(row.wins / row.games)}
              </TableCell>
              <TableCell
                className={cn(figure, row.left_book_first === null && absent)}
              >
                {row.left_book_first === null
                  ? NOT_AVAILABLE
                  : percent(row.left_book_first)}
              </TableCell>
              <TableCell
                className={cn(figure, row.average_exit_ply === null && absent)}
              >
                {row.average_exit_ply === null
                  ? NOT_AVAILABLE
                  : exitMove(row.average_exit_ply)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {leftOut > 0 && (
        <p className="text-sm text-muted-foreground">
          {`${unit(leftOut, "more opening")} with fewer games ${leftOut === 1 ? "isn't" : "aren't"} shown.`}
        </p>
      )}
    </section>
  );
}
