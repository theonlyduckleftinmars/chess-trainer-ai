import { useQuery } from "@tanstack/react-query";
import { FailureNotice } from "@/components/FailureNotice";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import {
  isRunning,
  latestSyncQuery,
  type Account,
  type Sync,
} from "@/lib/endpoints";
import { siteNames } from "@/lib/vocab";

const UNKNOWN_USERNAME = "unknown_username";

function games(count: number) {
  return count === 1 ? "1 game" : `${count} games`;
}

function waiting(account: Account) {
  return `Waiting to import ${account.username}'s games from ${siteNames[account.site]}.`;
}

function progress(sync: Sync, account: Account) {
  const site = siteNames[account.site];
  if (sync.status === "queued") return waiting(account);
  if (sync.status === "running") {
    return `Importing ${account.username}'s games from ${site}: ${games(sync.imported_count)} so far.`;
  }
  if (sync.imported_count === 0) {
    return `No new rated standard games were found for ${account.username} on ${site}.`;
  }
  const skipped =
    sync.skipped_count > 0
      ? ` ${sync.skipped_count} skipped: no rating or not standard chess.`
      : "";
  return `Imported ${games(sync.imported_count)} from ${account.username} on ${site}.${skipped}`;
}

function announcement(sync: Sync | null) {
  if (sync && isRunning(sync)) return "Importing your games.";
  if (sync?.status === "done") {
    return `Import finished: ${games(sync.imported_count)} imported.`;
  }
  return "";
}

export function ImportLine({
  account,
  starting,
  startError,
  onStart,
  onChangeUsername,
}: {
  account: Account;
  starting: boolean;
  startError: ApiError | null;
  onStart: () => void;
  onChangeUsername: () => void;
}) {
  const latest = useQuery(latestSyncQuery);

  if (latest.isError) {
    return (
      <FailureNotice
        error={latest.error}
        onRetry={() => void latest.refetch()}
      />
    );
  }
  if (latest.isPending) return <p role="status">Checking your import...</p>;

  const current = latest.data?.site === account.site ? latest.data : null;
  const sync = starting || startError ? null : current;
  let line;
  if (startError) {
    line = <FailureNotice error={startError} onRetry={onStart} />;
  } else if (starting) {
    line = <p>{waiting(account)}</p>;
  } else if (sync?.status === "failed") {
    const error = new ApiError(sync.error_code ?? "internal_error");
    line =
      error.code === UNKNOWN_USERNAME ? (
        <FailureNotice
          error={error}
          message={`We couldn't find ${account.username} on ${siteNames[account.site]}. Check the spelling and the site, then try again.`}
        >
          <Button variant="outline" size="sm" onClick={onChangeUsername}>
            Change username
          </Button>
        </FailureNotice>
      ) : (
        <FailureNotice error={error} onRetry={onStart} />
      );
  } else if (sync) {
    line = <p>{progress(sync, account)}</p>;
  } else {
    line = (
      <div className="grid justify-items-start gap-2">
        <p>The import hasn&apos;t started.</p>
        <Button variant="outline" size="sm" onClick={onStart}>
          Start the import
        </Button>
      </div>
    );
  }

  return (
    <>
      {line}
      <p role="status" className="sr-only">
        {announcement(sync)}
      </p>
    </>
  );
}
