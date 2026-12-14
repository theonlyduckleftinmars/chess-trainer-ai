import { Link } from "@tanstack/react-router";
import { RefreshCw } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { Card, CardInset } from "@/components/Card";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { sectionTitle } from "@/components/printStyles";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import { needsVerifying, type Account, type Sync } from "@/lib/endpoints";
import type { BeginImport } from "@/lib/useBeginImport";
import { cn } from "@/lib/utils";
import { siteNames } from "@/lib/vocab";
import { ago } from "./describe";
import { inCard } from "./inCard";
import { SiteTile } from "./SiteTile";
import { syncText } from "./syncText";

const NOTE_INDENT = "ml-9 min-[58rem]:max-lg:ml-0";
const ROW_ACTION =
  "text-sm min-[58rem]:max-lg:col-start-2 min-[58rem]:max-lg:justify-self-start";

function statusLine(
  account: Account,
  sync: Sync | null | undefined,
  begin: BeginImport,
  reviewing: number,
) {
  const asked = begin.variables?.site === account.site;
  if (asked && begin.isPending) return <Note>Waiting to start.</Note>;
  if (asked && begin.error) {
    return <FailureNotice error={begin.error} className={inCard} />;
  }
  if (needsVerifying(account)) {
    return <Note>Not verified, so syncing is paused.</Note>;
  }
  if (sync?.site !== account.site) return null;
  if (sync.status === "failed") {
    return (
      <FailureNotice
        error={new ApiError(sync.error_code ?? "internal_error")}
        onRetry={() => begin.mutate({ site: account.site })}
        className={inCard}
      />
    );
  }
  return <Note>{syncText(sync, reviewing)}</Note>;
}

function Note({ children }: { children: ReactNode }) {
  return <CardInset className="border text-small">{children}</CardInset>;
}

function Status({
  focus,
  ready,
  children,
}: {
  focus: boolean;
  ready: boolean;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const focused = useRef(false);

  useEffect(() => {
    if (!focus) {
      focused.current = false;
      return;
    }
    if (!ready || focused.current) return;
    focused.current = true;
    ref.current?.focus();
  }, [focus, ready]);

  return (
    <div ref={ref} tabIndex={-1} className={cn("outline-none", NOTE_INDENT)}>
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
  focusReady,
}: {
  account: Account;
  sync: Sync | null | undefined;
  syncPending: boolean;
  begin: BeginImport;
  reviewing: number;
  focusReady: boolean;
}) {
  if (syncPending && account.last_synced_at) {
    return (
      <div aria-hidden="true" className={cn("min-h-[3.25rem]", NOTE_INDENT)} />
    );
  }
  const line = statusLine(account, sync, begin, reviewing);
  const linkedHere =
    begin.variables?.site === account.site &&
    begin.variables.username !== undefined;
  return (
    line && (
      <Status focus={linkedHere} ready={focusReady}>
        {line}
      </Status>
    )
  );
}

function autoSyncing(accounts: Account[], now = Date.now()) {
  return accounts.some(
    (account) =>
      account.auto_sync_until !== null &&
      new Date(account.auto_sync_until).getTime() > now,
  );
}

export function AccountLines({
  accounts,
  sync,
  syncPending,
  busy,
  begin,
  reviewing,
  focusReady,
}: {
  accounts: Account[];
  sync: Sync | null | undefined;
  syncPending: boolean;
  busy: boolean;
  begin: BeginImport;
  reviewing: number;
  focusReady: boolean;
}) {
  return (
    <Card
      as="section"
      aria-labelledby="accounts-heading"
      className="grid gap-3"
    >
      <h2 id="accounts-heading" className={sectionTitle}>
        Linked chess accounts
      </h2>
      <ul className="grid gap-3">
        {accounts.map((account) => (
          <li key={account.site} className="grid gap-2">
            <div className="grid grid-cols-[1.5rem_minmax(0,1fr)_auto] items-start gap-x-3 min-[58rem]:max-lg:grid-cols-[1.5rem_minmax(0,1fr)]">
              <SiteTile site={account.site} />
              <p className="text-body">
                {siteNames[account.site]}
                <span className="block text-small text-muted">
                  {account.last_synced_at
                    ? `Imported ${ago(account.last_synced_at)}`
                    : "Not imported yet"}
                </span>
              </p>
              {needsVerifying(account) ? (
                <Button asChild variant="secondary" className={ROW_ACTION}>
                  <Link
                    to="/settings"
                    aria-label={`Verify ${siteNames[account.site]}`}
                  >
                    Verify
                    <ArrowGlyph />
                  </Link>
                </Button>
              ) : (
                <FormButton
                  variant="secondary"
                  className={ROW_ACTION}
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
              focusReady={focusReady}
            />
          </li>
        ))}
      </ul>
      {autoSyncing(accounts) && (
        <p className="text-small text-muted">
          New games sync on their own. Sync brings them in now.
        </p>
      )}
    </Card>
  );
}
