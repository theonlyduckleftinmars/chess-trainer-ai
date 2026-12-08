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

const UNKNOWN_USERNAME = "unknown_username";

function games(count: number) {
  return count === 1 ? "1 game" : `${count} games`;
}

function progress(sync: Sync) {
  if (sync.status === "queued") return "Waiting to start.";
  if (sync.status === "running") {
    return `Importing... ${games(sync.imported_count)} so far.`;
  }
  if (sync.imported_count === 0) return "No rated standard games were found.";
  const skipped =
    sync.skipped_count > 0
      ? ` ${sync.skipped_count} skipped: no rating or not standard chess.`
      : "";
  return `Imported ${games(sync.imported_count)}.${skipped}`;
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
    line = <p>Waiting to start.</p>;
  } else if (sync?.status === "failed") {
    const error = new ApiError(sync.error_code ?? "internal_error");
    line =
      error.code === UNKNOWN_USERNAME ? (
        <FailureNotice error={error}>
          <Button variant="outline" size="sm" onClick={onChangeUsername}>
            Change username
          </Button>
        </FailureNotice>
      ) : (
        <FailureNotice error={error} onRetry={onStart} />
      );
  } else if (sync) {
    line = <p>{progress(sync)}</p>;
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
