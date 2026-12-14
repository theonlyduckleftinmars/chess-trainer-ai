import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { LinkForm } from "@/components/LinkForm";
import { FormButton } from "@/components/FormButton";
import { Card } from "@/components/Card";
import { notice, sectionTitle } from "@/components/printStyles";
import { UnlinkDialog } from "@/components/UnlinkDialog";
import { ApiError } from "@/lib/api";
import {
  accountsQuery,
  linkAccount,
  unlinkAccount,
  type Account,
} from "@/lib/endpoints";
import { useShownOnce } from "@/lib/useShownOnce";
import { useUserMutation } from "@/lib/userMutation";
import { cn, textLink } from "@/lib/utils";
import { siteNames, sites, type Site } from "@/lib/vocab";
import { AutoSyncLine } from "./AutoSyncLine";
import { VERIFIED } from "./lichessReturn";
import { VerifyLine } from "./VerifyLine";

export function ChessAccountsSection() {
  const queryClient = useQueryClient();
  const accounts = useQuery(accountsQuery);
  const verifyResult = useShownOnce("lichessVerify");
  const [unlinking, setUnlinking] = useState<Account | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const focusLost = useRef(false);
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: accountsQuery.queryKey });

  const link = useUserMutation({
    mutationFn: ({ site, username }: { site: Site; username: string }, owner) =>
      linkAccount(site, username, owner),
    onSettled: refresh,
  });
  const unlink = useUserMutation({
    mutationFn: unlinkAccount,
    onSuccess: () => {
      focusLost.current = true;
    },
    onSettled: async () => {
      setUnlinking(null);
      link.reset();
      await refresh();
    },
  });

  useEffect(() => {
    if (focusLost.current && document.activeElement === document.body) {
      heading.current?.focus();
    }
    focusLost.current = false;
  }, [accounts.data]);

  let content;
  if (accounts.isPending) {
    content = (
      <p role="status" className="min-h-80 text-muted">
        Loading...
      </p>
    );
  } else if (accounts.isError) {
    content = (
      <FailureNotice
        error={accounts.error}
        onRetry={() => void accounts.refetch()}
      />
    );
  } else {
    content = (
      <ul className="grid gap-6">
        {sites.map((site) => {
          const account = accounts.data.find((a) => a.site === site);
          const asked = link.variables?.site === site;
          const linkError = asked ? link.error : null;
          return (
            <li
              key={site}
              className="border-t pt-6 first:border-t-0 first:pt-0"
            >
              {account ? (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
                    <p>
                      {siteNames[site]}: <strong>{account.username}</strong>
                    </p>
                    <FormButton
                      variant="outline"
                      aria-label={`Unlink ${siteNames[site]}`}
                      onClick={() => {
                        unlink.reset();
                        setUnlinking(account);
                      }}
                    >
                      Unlink
                    </FormButton>
                  </div>
                  {site === "lichess" && <VerifyLine account={account} />}
                  <AutoSyncLine account={account} />
                  {linkError && <FailureNotice error={linkError} />}
                </>
              ) : (
                <>
                  <p className="mb-2">{siteNames[site]}: not linked.</p>
                  <LinkForm
                    fixedSite={site}
                    submitLabel="Link"
                    pendingLabel={asked ? "Linking..." : "Link"}
                    pending={link.isPending}
                    error={linkError}
                    onLink={(values) => link.mutate(values)}
                  />
                </>
              )}
            </li>
          );
        })}
      </ul>
    );
  }

  return (
    <Card as="section" aria-labelledby="accounts-heading">
      <h2
        id="accounts-heading"
        ref={heading}
        tabIndex={-1}
        className={cn(sectionTitle, "mb-4 outline-none")}
      >
        Chess accounts
      </h2>
      {verifyResult === VERIFIED && (
        <p role="status" className={cn(notice, "mb-4")}>
          Your Lichess account is verified.{" "}
          <Link to="/games" className={textLink}>
            Go to Games
          </Link>{" "}
          and press Sync to import.
        </p>
      )}
      {verifyResult && verifyResult !== VERIFIED && (
        <div className="mb-4">
          <FailureNotice error={new ApiError(verifyResult)} />
        </div>
      )}
      {content}
      <p role="status" className="mt-4 text-sm">
        {link.isSuccess && (
          <>
            Linked.{" "}
            <Link to="/games" className={textLink}>
              Go to Games
            </Link>{" "}
            and press Sync to import.
          </>
        )}
      </p>
      {unlink.error && !unlinking && <FailureNotice error={unlink.error} />}
      <UnlinkDialog
        account={unlinking}
        pending={unlink.isPending}
        onConfirm={(account) => unlink.mutate(account.site)}
        onClose={() => setUnlinking(null)}
      />
    </Card>
  );
}
