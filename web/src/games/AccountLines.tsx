import { Link } from "@tanstack/react-router";
import { RefreshCw } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { notice, rowLink } from "@/components/printStyles";
import { ApiError } from "@/lib/api";
import { needsVerifying, type Account, type Sync } from "@/lib/endpoints";
import type { BeginImport } from "@/lib/useBeginImport";
import { cn } from "@/lib/utils";
import { siteNames } from "@/lib/vocab";
import { ago } from "./describe";
import { syncText } from "./syncText";

function statusLine(
  account: Account,
  sync: Sync | null | undefined,
  begin: BeginImport,
  reviewing: number,
) {
  const asked = begin.variables?.site === account.site;
  if (asked && begin.isPending) {
    return <p className={notice}>Waiting to start.</p>;
  }
  if (asked && begin.error) return <FailureNotice error={begin.error} />;
  if (needsVerifying(account)) return null;
  if (sync?.site !== account.site) return null;
  if (sync.status === "failed") {
    return (
      <FailureNotice
        error={new ApiError(sync.error_code ?? "internal_error")}
        onRetry={() => begin.mutate({ site: account.site })}
      />
    );
  }
  return <p className={notice}>{syncText(sync, reviewing)}</p>;
}

function Status({ focus, children }: { focus: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (focus) ref.current?.focus();
  }, [focus]);

  return (
    <div ref={ref} tabIndex={-1} className="outline-none">
      {children}
    </div>
  );
}

function Detail({
  account,
  sync,
  syncPending,
  begin,
  reviewing,
}: {
  account: Account;
  sync: Sync | null | undefined;
  syncPending: boolean;
  begin: BeginImport;
  reviewing: number;
}) {
  if (syncPending && account.last_synced_at) {
    return <div aria-hidden="true" className={cn(notice, "min-h-[3.25rem]")} />;
  }
  const line = statusLine(account, sync, begin, reviewing);
  const linkedHere =
    begin.variables?.site === account.site &&
    begin.variables.username !== undefined;
  return line && <Status focus={linkedHere}>{line}</Status>;
}

export function AccountLines({
  accounts,
  sync,
  syncPending,
  busy,
  begin,
  reviewing,
}: {
  accounts: Account[];
  sync: Sync | null | undefined;
  syncPending: boolean;
  busy: boolean;
  begin: BeginImport;
  reviewing: number;
}) {
  return (
    <ul className="grid gap-3">
      {accounts.map((account) => (
        <li key={account.site} className="grid gap-2">
          <div className="grid grid-cols-[1fr_auto] items-center gap-x-3 text-sm sm:flex">
            <p>
              {siteNames[account.site]}:{" "}
              {account.last_synced_at
                ? `imported ${ago(account.last_synced_at)}`
                : "not imported yet"}
            </p>
            {needsVerifying(account) ? (
              <Link to="/settings" className={rowLink}>
                Verify your {siteNames[account.site]} account to sync
              </Link>
            ) : (
              <FormButton
                variant="outline"
                aria-label={`Sync ${siteNames[account.site]}`}
                disabled={busy}
                onClick={() => begin.mutate({ site: account.site })}
              >
                <RefreshCw aria-hidden="true" />
                Sync
              </FormButton>
            )}
          </div>
          <Detail
            account={account}
            sync={sync}
            syncPending={syncPending}
            begin={begin}
            reviewing={reviewing}
          />
        </li>
      ))}
    </ul>
  );
}
