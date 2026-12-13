import { useQuery } from "@tanstack/react-query";
import { useSearch } from "@tanstack/react-router";
import { passwordChanged } from "@/auth/messages";
import { FailureNotice } from "@/components/FailureNotice";
import { LinkForm } from "@/components/LinkForm";
import { PageHeading } from "@/components/PageHeading";
import { notice } from "@/components/printStyles";
import { accountsQuery } from "@/lib/endpoints";
import { useBeginImport, type BeginImport } from "@/lib/useBeginImport";
import { useShownOnce } from "@/lib/useShownOnce";
import { GoalsCard } from "./GoalsCard";
import { LinkedGames } from "./LinkedGames";

function LinkPrompt({ begin }: { begin: BeginImport }) {
  return (
    <div className="grid max-w-xl gap-6">
      <p>Link your chess.com or Lichess account to see your games.</p>
      <LinkForm
        submitLabel="Link and import"
        pendingLabel="Linking..."
        pending={begin.isPending}
        error={begin.error}
        onLink={(values) => begin.mutate(values)}
      />
      <GoalsCard />
    </div>
  );
}

export function GamesPage() {
  const { page = 1, ...filter } = useSearch({ from: "/signed-in/games" });
  const changed = useShownOnce("passwordChanged");
  const accounts = useQuery(accountsQuery);

  const begin = useBeginImport();

  let content;
  if (accounts.data === undefined) {
    content = accounts.isError ? (
      <FailureNotice
        error={accounts.error}
        onRetry={() => void accounts.refetch()}
      />
    ) : (
      <p role="status" className="py-3 text-muted-foreground">
        Loading...
      </p>
    );
  } else if (accounts.data.length === 0) {
    content = <LinkPrompt begin={begin} />;
  } else {
    content = (
      <LinkedGames
        accounts={accounts.data}
        begin={begin}
        filter={filter}
        page={page}
      />
    );
  }

  return (
    <>
      <PageHeading>Your games</PageHeading>
      <div className="grid gap-6">
        {changed && (
          <p role="status" className={notice}>
            {passwordChanged}
          </p>
        )}
        {accounts.data !== undefined && accounts.isError && (
          <FailureNotice
            error={accounts.error}
            onRetry={() => void accounts.refetch()}
          />
        )}
        {content}
      </div>
    </>
  );
}
