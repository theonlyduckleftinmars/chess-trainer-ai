import { useQuery } from "@tanstack/react-query";
import { Mono } from "@/components/Mono";
import { puzzlesQuery } from "@/lib/puzzles";

const NO_FILTER = {};
const FIRST_BATCH = 0;

export default function PuzzleCounts() {
  const batch = useQuery(puzzlesQuery(NO_FILTER, FIRST_BATCH)).data;
  if (!batch || batch.games === 0) return null;

  return (
    <>
      <p className="text-title font-normal tracking-[-0.035em] lg:text-[1.75rem] lg:leading-[1.2]">
        <Mono>{batch.due}</Mono> to repeat, <Mono>{batch.new}</Mono> new
      </p>
      <p className="text-small text-muted">
        {batch.games === 1
          ? "From your newest reviewed game."
          : `From your ${batch.games} newest reviewed games.`}{" "}
        Missed ones come back sooner.
      </p>
    </>
  );
}
