import { useState } from "react";
import type { Puzzles } from "@/lib/puzzles";
import { PuzzleView } from "./PuzzleView";

export function Practice({
  batch,
  focus,
  onNext,
  onBatchDone,
  onStale,
}: {
  batch: Puzzles;
  focus: boolean;
  onNext: () => void;
  onBatchDone: () => void;
  onStale: () => void;
}) {
  const [index, setIndex] = useState(0);
  const finished = batch.puzzles.slice(0, index);
  const repeats = finished.filter((puzzle) => puzzle.repeat).length;
  const puzzle = batch.puzzles[index];

  function next() {
    onNext();
    if (index + 1 < batch.puzzles.length) setIndex(index + 1);
    else onBatchDone();
  }

  return (
    <div className="grid gap-6">
      <PuzzleView
        key={`${puzzle.game_id}:${puzzle.half_move}`}
        puzzle={puzzle}
        index={index}
        total={batch.puzzles.length}
        focus={focus}
        onNext={next}
        onStale={onStale}
      />
      <p>
        {Math.max(batch.due - repeats, 0)} to repeat,{" "}
        {Math.max(batch.new - (finished.length - repeats), 0)} new. From your{" "}
        {batch.games === 1
          ? "newest reviewed game"
          : `${batch.games} newest reviewed games`}
        .
      </p>
    </div>
  );
}
