import { useQuery } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";
import { FailureNotice } from "@/components/FailureNotice";
import { PageHeading } from "@/components/PageHeading";
import { unit } from "@/games/describe";
import { repertoireQuery, type Repertoire } from "@/lib/endpoints";
import type { RepertoireFilter } from "@/lib/gameFilter";
import { textLink } from "@/lib/utils";
import { namedLinesMeaning } from "@/lib/vocab";
import { RepertoireFilters } from "./RepertoireFilters";
import { RepertoireTable } from "./RepertoireTable";

function GamesLink({ children }: { children: string }) {
  return (
    <Link to="/games" className={textLink}>
      {children}
    </Link>
  );
}

function Untagged({ count }: { count: number }) {
  return (
    <p>
      {`${unit(count, "game")} ${count === 1 ? "isn't" : "aren't"} labelled yet. Press Sync.`}{" "}
      <GamesLink>Go to your games</GamesLink>
    </p>
  );
}

function Results({
  data,
  filter,
}: {
  data: Repertoire;
  filter: RepertoireFilter;
}) {
  const empty = data.white.openings.length + data.black.openings.length === 0;
  const filtered = filter.site !== undefined || filter.time_class !== undefined;
  return (
    <>
      {data.untagged_games > 0 && <Untagged count={data.untagged_games} />}
      {empty ? (
        data.untagged_games === 0 &&
        (filtered ? (
          <p>No games match these filters.</p>
        ) : (
          <p>
            There are no games to show yet.{" "}
            <GamesLink>Go to your games</GamesLink>
          </p>
        ))
      ) : (
        <>
          <RepertoireTable
            color="white"
            rows={data.white.openings}
            leftOut={data.white.left_out}
            filter={filter}
          />
          <RepertoireTable
            color="black"
            rows={data.black.openings}
            leftOut={data.black.left_out}
            filter={filter}
          />
        </>
      )}
    </>
  );
}

export function RepertoirePage() {
  const filter = useSearch({ from: "/signed-in/repertoire" });
  const repertoire = useQuery(repertoireQuery(filter));

  return (
    <div className="grid gap-4">
      <PageHeading>Your repertoire</PageHeading>
      <p className="text-sm text-muted-foreground">
        {namedLinesMeaning} &quot;Left named lines first&quot; is how often you
        played the first move that left them.
      </p>
      <RepertoireFilters filter={filter} />
      {repertoire.isError && (
        <FailureNotice
          error={repertoire.error}
          onRetry={() => void repertoire.refetch()}
        />
      )}
      {repertoire.data ? (
        <Results data={repertoire.data} filter={filter} />
      ) : (
        !repertoire.isError && <p role="status">Loading your repertoire...</p>
      )}
    </div>
  );
}
