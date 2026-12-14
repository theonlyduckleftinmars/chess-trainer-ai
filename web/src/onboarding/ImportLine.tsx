import { useQuery } from "@tanstack/react-query";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { notice } from "@/components/printStyles";
import { VerifyButton } from "@/components/VerifyButton";
import { ApiError } from "@/lib/api";
import {
  isRunning,
  latestSyncQuery,
  needsVerifying,
  type Account,
  type Sync,
} from "@/lib/endpoints";
import { cn } from "@/lib/utils";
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

  if (needsVerifying(account)) {
    return (
      <div className={cn(notice, "grid justify-items-start gap-3")}>
        <p>Verify your Lichess account to start the import.</p>
        <VerifyButton variant="secondary" />
      </div>
    );
  }
  if (latest.isError) {
    return (
      <FailureNotice
        error={latest.error}
        onRetry={() => void latest.refetch()}
      />
    );
  }
  if (latest.isPending) {
    return (
      <p role="status" className="text-muted">
        Checking your import...
      </p>
    );
  }

  const current = latest.data?.site === account.site ? latest.data : null;
  const sync = starting || startError ? null : current;
  let line;
  if (startError) {
    line = <FailureNotice error={startError} onRetry={onStart} />;
  } else if (starting) {
    line = <p className={notice}>{waiting(account)}</p>;
  } else if (sync?.status === "failed") {
    const error = new ApiError(sync.error_code ?? "internal_error");
    line =
      error.code === UNKNOWN_USERNAME ? (
        <FailureNotice
          error={error}
          message={`We couldn't find ${account.username} on ${siteNames[account.site]}. Check the spelling and the site, then try again.`}
        >
          <FormButton variant="outline" onClick={onChangeUsername}>
            Change username
          </FormButton>
        </FailureNotice>
      ) : (
        <FailureNotice error={error} onRetry={onStart} />
      );
  } else if (sync) {
    line = <p className={notice}>{progress(sync, account)}</p>;
  } else {
    line = (
      <div className={cn(notice, "grid justify-items-start gap-3")}>
        <p>The import hasn&apos;t started.</p>
        <FormButton variant="outline" onClick={onStart}>
          Start the import
        </FormButton>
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
