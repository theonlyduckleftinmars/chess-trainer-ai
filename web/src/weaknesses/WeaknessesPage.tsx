import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { FailureNotice } from "@/components/FailureNotice";
import { PageHeading } from "@/components/PageHeading";
import { notice, rowLink } from "@/components/printStyles";
import { SiteFilters } from "@/components/SiteFilters";
import { Goals, Strip } from "@/games/GoalLine";
import { weaknessesQuery, type Weaknesses } from "@/lib/endpoints";
import type { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";
import { PhaseTable } from "./PhaseTable";
import { TypeTable } from "./TypeTable";

const RATE_LIMITED = "rate_limited";
const noticeWithLink = cn(
  notice,
  "flex w-fit max-w-full flex-wrap items-center gap-x-4 gap-y-2",
);

function Failure({ error, retry }: { error: ApiError; retry: () => void }) {
  return error.code === RATE_LIMITED ? (
    <FailureNotice
      error={error}
      message="You've asked for this too often. Try again in a minute."
    />
  ) : (
    <FailureNotice error={error} onRetry={retry} />
  );
}

function Nothing({ filtered }: { filtered: boolean }) {
  return (
    <p className={noticeWithLink}>
      {filtered
        ? "None of your reviewed games match these filters."
        : "You have no reviewed games yet. Review a game and your weak spots show up here."}{" "}
      <Link to="/games" className={rowLink}>
        Go to your games
      </Link>
    </p>
  );
}

function Results({ data, filtered }: { data: Weaknesses; filtered: boolean }) {
  if (data.games === 0) return <Nothing filtered={filtered} />;
  const hasGoal = data.goals.length > 0;
  return (
    <div className="grid gap-8">
      <p>
        Based on your{" "}
        {data.games === 1
          ? "newest reviewed game"
          : `${data.games} newest reviewed games`}
        .
      </p>
      <div className="grid gap-3">
        <Strip>
          <Goals goals={data.goals} />
        </Strip>
        {!hasGoal && (
          <p className="max-w-[65ch] text-sm text-muted-foreground">
            With no goal, your moves are judged at a middle level, and we
            can&apos;t compare them with players at your goal.
          </p>
        )}
      </div>
      {data.types.length === 0 ? (
        <p className={notice}>No moves were flagged in these games.</p>
      ) : (
        <div className="grid gap-12">
          <PhaseTable rows={data.phases} />
          <TypeTable rows={data.types} hasGoal={hasGoal} />
        </div>
      )}
    </div>
  );
}

export function WeaknessesPage() {
  const filter = useSearch({ from: "/signed-in/weaknesses" });
  const navigate = useNavigate({ from: "/weaknesses" });
  const weaknesses = useQuery(weaknessesQuery(filter));
  const filtered = filter.site !== undefined || filter.time_class !== undefined;

  return (
    <div>
      <PageHeading>Your weak spots</PageHeading>
      <p className="mb-6 max-w-[65ch] text-muted-foreground">
        The moves we flagged in your reviewed games, grouped by when in the game
        they happened and by what went wrong.
      </p>
      <SiteFilters
        filter={filter}
        onChange={(search) => void navigate({ search, replace: true })}
      />
      <div className="mt-8 grid gap-8">
        {weaknesses.isError && (
          <Failure
            error={weaknesses.error}
            retry={() => void weaknesses.refetch()}
          />
        )}
        {weaknesses.data ? (
          <Results data={weaknesses.data} filtered={filtered} />
        ) : (
          !weaknesses.isError && (
            <p role="status" className="text-muted-foreground">
              Loading your weak spots...
            </p>
          )
        )}
      </div>
    </div>
  );
}
