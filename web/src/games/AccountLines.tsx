import { FailureNotice } from "@/components/FailureNotice";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import type { Account, Sync } from "@/lib/endpoints";
import type { useBeginImport } from "@/lib/useBeginImport";
import { siteNames } from "@/lib/vocab";
import { ago } from "./describe";
import { syncText } from "./syncText";

type Begin = ReturnType<typeof useBeginImport>;

function Detail({
  account,
  sync,
  begin,
  reviewing,
}: {
  account: Account;
  sync: Sync | null | undefined;
  begin: Begin;
  reviewing: number;
}) {
  const asked = begin.variables?.site === account.site;
  if (asked && begin.isPending) return <p>Waiting to start.</p>;
  if (asked && begin.error) return <FailureNotice error={begin.error} />;
  if (sync?.site !== account.site) return null;
  if (sync.status === "failed") {
    return (
      <FailureNotice
        error={new ApiError(sync.error_code ?? "internal_error")}
        onRetry={() => begin.mutate({ site: account.site })}
      />
    );
  }
  return <p>{syncText(sync, reviewing)}</p>;
}

export function AccountLines({
  accounts,
  sync,
  busy,
  begin,
  reviewing,
}: {
  accounts: Account[];
  sync: Sync | null | undefined;
  busy: boolean;
  begin: Begin;
  reviewing: number;
}) {
  return (
    <ul className="grid gap-3">
      {accounts.map((account) => (
        <li key={account.site} className="grid gap-2">
          <div className="flex items-center justify-between gap-4">
            <p>
              {siteNames[account.site]}:{" "}
              {account.last_synced_at
                ? `imported ${ago(account.last_synced_at)}`
                : "not imported yet"}
            </p>
            <Button
              variant="outline"
              size="sm"
              className="max-md:h-11"
              aria-label={`Sync ${siteNames[account.site]}`}
              disabled={busy}
              onClick={() => begin.mutate({ site: account.site })}
            >
              Sync
            </Button>
          </div>
          <Detail
            account={account}
            sync={sync}
            begin={begin}
            reviewing={reviewing}
          />
        </li>
      ))}
    </ul>
  );
}
