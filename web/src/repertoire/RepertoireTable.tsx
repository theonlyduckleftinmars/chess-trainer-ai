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
import { cn, textLink } from "@/lib/utils";
import { colorNames, type Color } from "@/lib/vocab";
import { exitMove, percent } from "./format";

const NOT_AVAILABLE = "n/a";
const wrapped = "whitespace-normal";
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

  if (rows.length === 0) return <p>No games as {colorNames[side]}.</p>;
  return (
    <section className="grid min-w-0 gap-2">
      <h2 id={headingId} className="font-semibold">
        As {colorNames[side]}
      </h2>
      <Table aria-labelledby={headingId}>
        <TableHeader>
          <TableRow>
            {columns.map((name) => (
              <TableHead key={name} className={wrapped}>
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
                    textLink,
                    "max-md:inline-flex max-md:min-h-11 max-md:items-center",
                  )}
                >
                  {row.opening}
                </Link>
              </TableCell>
              <TableCell>{row.games}</TableCell>
              <TableCell>{percent(row.wins / row.games)}</TableCell>
              <TableCell>
                {row.left_book_first === null
                  ? NOT_AVAILABLE
                  : percent(row.left_book_first)}
              </TableCell>
              <TableCell>
                {row.average_exit_ply === null
                  ? NOT_AVAILABLE
                  : exitMove(row.average_exit_ply)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {leftOut > 0 && (
        <p className="text-sm">
          {`${unit(leftOut, "more opening")} with fewer games ${leftOut === 1 ? "isn't" : "aren't"} shown.`}
        </p>
      )}
    </section>
  );
}
