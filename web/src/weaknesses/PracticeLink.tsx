import { Link } from "@tanstack/react-router";
import { rowLink } from "@/components/printStyles";
import type { PuzzleFilter } from "@/lib/puzzles";
import { cn } from "@/lib/utils";

export function PracticeLink({
  filter,
  row,
}: {
  filter: PuzzleFilter;
  row: string;
}) {
  return (
    <Link
      to="/puzzles"
      search={filter}
      aria-label={`Practice these: ${row}`}
      className={cn(rowLink, "whitespace-nowrap max-md:text-sm")}
    >
      Practice these
    </Link>
  );
}
