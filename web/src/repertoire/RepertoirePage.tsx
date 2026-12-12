import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useRef } from "react";
import { EmptyState } from "@/components/EmptyState";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { PageHeading } from "@/components/PageHeading";
import { notice, rowLink } from "@/components/printStyles";
import { SiteFilters } from "@/components/SiteFilters";
import { TablesSkeleton } from "@/components/Skeletons";
import { unit } from "@/games/describe";
import { repertoireQuery, type Repertoire } from "@/lib/endpoints";
import type { RepertoireFilter } from "@/lib/gameFilter";
import { cn } from "@/lib/utils";
import { namedLinesMeaning } from "@/lib/vocab";
import { RepertoireTable } from "./RepertoireTable";

const noticeWithLink = cn(
  notice,
  "flex w-fit max-w-full flex-wrap items-center gap-x-4 gap-y-2",
);

function GamesLink({ children }: { children: string }) {
  return (
    <Link to="/games" className={rowLink}>
      {children}
    </Link>
  );
}

function Untagged({ count }: { count: number }) {
  return (
    <p className={noticeWithLink}>
      {`${unit(count, "game")} ${count === 1 ? "isn't" : "aren't"} labelled yet. Press Sync.`}{" "}
      <GamesLink>Go to your games</GamesLink>
    </p>
  );
}

function Results({
  data,
  filter,
  onShowAll,
}: {
  data: Repertoire;
  filter: RepertoireFilter;
  onShowAll: () => void;
}) {
  const empty = data.white.length + data.black.length === 0;
  const filtered = filter.site !== undefined || filter.time_class !== undefined;
  return (
    <div className="grid gap-8">
      {data.untagged_games > 0 && <Untagged count={data.untagged_games} />}
      {empty ? (
        data.untagged_games === 0 &&
        (filtered ? (
          <EmptyState title="No openings match these filters">
            <FormButton variant="outline" onClick={onShowAll}>
              Show all openings
            </FormButton>
          </EmptyState>
        ) : (
          <p className={noticeWithLink}>
            There are no games to show yet.{" "}
            <GamesLink>Go to your games</GamesLink>
          </p>
        ))
      ) : (
        <div className="grid gap-12">
          <RepertoireTable
            side="white"
            rows={data.white}
            leftOut={data.left_out.white}
            filter={filter}
          />
          <RepertoireTable
            side="black"
            rows={data.black}
            leftOut={data.left_out.black}
            filter={filter}
          />
        </div>
      )}
    </div>
  );
}

export function RepertoirePage() {
  const filter = useSearch({ from: "/signed-in/repertoire" });
  const navigate = useNavigate({ from: "/repertoire" });
  const repertoire = useQuery(repertoireQuery(filter));
  const filters = useRef<HTMLDivElement>(null);

  function showAll() {
    void navigate({ search: {}, replace: true });
    filters.current?.querySelector("select")?.focus();
  }

  return (
    <div>
      <PageHeading>Your repertoire</PageHeading>
      <p className="mb-6 max-w-[65ch] text-muted-foreground">
        {namedLinesMeaning} &quot;Left named lines first&quot; is how often you
        played the first move that left them.
      </p>
      <SiteFilters
        ref={filters}
        filter={filter}
        onChange={(search) => void navigate({ search, replace: true })}
      />
      <div className="mt-8 grid gap-8">
        {repertoire.isError && (
          <FailureNotice
            error={repertoire.error}
            onRetry={() => void repertoire.refetch()}
          />
        )}
        {repertoire.data ? (
          <Results data={repertoire.data} filter={filter} onShowAll={showAll} />
        ) : (
          !repertoire.isError && (
            <>
              <p role="status" className="text-muted-foreground">
                Loading your repertoire...
              </p>
              <TablesSkeleton count={1} />
            </>
          )
        )}
      </div>
    </div>
  );
}
