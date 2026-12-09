import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { FailureNotice } from "@/components/FailureNotice";
import { LinkForm } from "@/components/LinkForm";
import { Button } from "@/components/ui/button";
import {
  accountsQuery,
  linkAccount,
  unlinkAccount,
  type Account,
} from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";
import { textLink } from "@/lib/utils";
import { siteNames, sites, type Site } from "@/lib/vocab";

export function ChessAccountsSection() {
  const queryClient = useQueryClient();
  const accounts = useQuery(accountsQuery);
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
    content = <p role="status">Loading...</p>;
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
          return (
            <li key={site}>
              {account ? (
                <div className="flex items-center justify-between gap-4">
                  <p>
                    {siteNames[site]}: <strong>{account.username}</strong>
                  </p>
                  <Button
                    variant="outline"
                    size="sm"
                    aria-label={`Unlink ${siteNames[site]}`}
                    onClick={() => {
                      unlink.reset();
                      setUnlinking(account);
                    }}
                  >
                    Unlink
                  </Button>
                </div>
              ) : (
                <>
                  <p className="mb-2">{siteNames[site]}: not linked.</p>
                  <LinkForm
                    fixedSite={site}
                    submitLabel="Link"
                    pendingLabel="Linking..."
                    pending={link.isPending}
                    error={link.variables?.site === site ? link.error : null}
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
    <section aria-labelledby="accounts-heading">
      <h2
        id="accounts-heading"
        ref={heading}
        tabIndex={-1}
        className="mb-4 text-lg font-semibold outline-none"
      >
        Chess accounts
      </h2>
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
      <ConfirmDialog
        open={unlinking !== null}
        title={`Unlink ${unlinking ? siteNames[unlinking.site] : ""}?`}
        confirmLabel="Unlink"
        pendingLabel="Unlinking..."
        pending={unlink.isPending}
        onConfirm={() => unlinking && unlink.mutate(unlinking.site)}
        onClose={() => setUnlinking(null)}
      >
        <p>
          This deletes the games imported from {unlinking?.username} on{" "}
          {unlinking ? siteNames[unlinking.site] : ""}, and their reviews. Your
          goals stay. You can link the account again and import again.
        </p>
      </ConfirmDialog>
    </section>
  );
}
