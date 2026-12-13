import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useState, type ReactNode } from "react";
import { PageHeading } from "@/components/PageHeading";
import { notice, rowLink, sectionHead } from "@/components/printStyles";
import { ReadFailure } from "@/components/ReadFailure";
import { dayOf } from "@/games/describe";
import { puzzlesQuery, type PuzzleFilter, type Puzzles } from "@/lib/puzzles";
import { Practice } from "./Practice";
import { PuzzleFilters } from "./PuzzleFilters";
import { Stage } from "./Stage";

const GOAL_BANDS =
  "Small inaccuracies are only flagged at goals of 1600 and up on chess.com, and 1800 and up on Lichess.";

function Empty({
  title,
  focus,
  children,
}: {
  title: string;
  focus: boolean;
  children: ReactNode;
}) {
  return (
    <div className="grid justify-items-start gap-3">
      <Stage focus={focus} className={sectionHead}>
        {title}
      </Stage>
      <p className="max-w-[65ch]">{children}</p>
    </div>
  );
}

function Nothing({
  batch,
  filtered,
  focus,
}: {
  batch: Puzzles;
  filtered: boolean;
  focus: boolean;
}) {
  if (batch.games === 0) {
    return (
      <Empty title="No reviewed games yet" focus={focus}>
        Puzzles come from the mistakes in your reviewed games. Review a game
        first.{" "}
        <Link to="/games" className={rowLink}>
          Go to your games
        </Link>
      </Empty>
    );
  }
  if (batch.next_due_at !== null) {
    return (
      <Empty title="You're done for now" focus={focus}>
        Your next puzzle comes back on {dayOf(batch.next_due_at)}.
      </Empty>
    );
  }
  if (filtered) {
    return (
      <Empty title="No puzzles match these filters" focus={focus}>
        Your reviewed games have no flagged moves of this kind. Try another
        filter.
      </Empty>
    );
  }
  return (
    <Empty title="No puzzles yet" focus={focus}>
      None of your moves in your {batch.games} newest reviewed games were
      flagged at your goal. {GOAL_BANDS}
    </Empty>
  );
}

function Loading({ focus }: { focus: boolean }) {
  return focus ? (
    <Stage focus>Loading your next puzzles...</Stage>
  ) : (
    <p role="status" className="text-muted-foreground">
      Loading your puzzles...
    </p>
  );
}

export function PuzzlesPage() {
  const filter = useSearch({ from: "/signed-in/puzzles" });
  const navigate = useNavigate({ from: "/puzzles" });
  const [batch, setBatch] = useState(0);
  const [moved, setMoved] = useState(false);
  const [dropped, setDropped] = useState(false);
  const puzzles = useQuery(puzzlesQuery(filter, batch));
  const filtered = filter.type !== undefined || filter.phase !== undefined;

  function change(search: PuzzleFilter) {
    setMoved(false);
    setDropped(false);
    void navigate({ search, replace: true });
  }

  function dropPuzzle() {
    setMoved(true);
    setDropped(true);
    setBatch((n) => n + 1);
  }

  return (
    <div>
      <PageHeading className="mb-2 lg:mb-4">Practice puzzles</PageHeading>
      <PuzzleFilters filter={filter} onChange={change} />
      <div className="mt-4 grid gap-6">
        {dropped && (
          <p role="status" className={notice}>
            That puzzle isn&apos;t available any more, so here are fresh ones.
          </p>
        )}
        {puzzles.isError && (
          <>
            {moved && <Stage focus>We couldn&apos;t load your puzzles</Stage>}
            <ReadFailure
              error={puzzles.error}
              retry={() => {
                setMoved(true);
                void puzzles.refetch();
              }}
            />
          </>
        )}
        {puzzles.data ? (
          puzzles.data.puzzles.length === 0 ? (
            <Nothing batch={puzzles.data} filtered={filtered} focus={moved} />
          ) : (
            <Practice
              key={batch}
              batch={puzzles.data}
              focus={moved}
              onNext={() => {
                setMoved(true);
                setDropped(false);
              }}
              onBatchDone={() => setBatch((n) => n + 1)}
              onStale={dropPuzzle}
            />
          )
        ) : (
          !puzzles.isError && <Loading focus={moved} />
        )}
      </div>
    </div>
  );
}
