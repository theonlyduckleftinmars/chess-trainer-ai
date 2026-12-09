import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { GoalForm } from "@/components/GoalForm";
import { LinkForm } from "@/components/LinkForm";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { UnlinkDialog } from "@/components/UnlinkDialog";
import { ApiError, assertShown } from "@/lib/api";
import {
  accountsQuery,
  goalsQuery,
  isRunning,
  latestSync,
  latestSyncQuery,
  saveGoal,
  startSync,
  linkAccount,
  unlinkAccount,
  type Account,
} from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";
import type { Site } from "@/lib/vocab";
import { ImportLine } from "./ImportLine";

const ALREADY_RUNNING = "sync_already_running";

function StepHeading({ children }: { children: string }) {
  const ref = useRef<HTMLHeadingElement>(null);
  const shown = useRef(false);
  useEffect(() => {
    if (shown.current) ref.current?.focus();
    shown.current = true;
  }, [children]);
  return (
    <h2
      ref={ref}
      tabIndex={-1}
      className="mb-4 text-lg font-semibold outline-none"
    >
      {children}
    </h2>
  );
}

export function WelcomePage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const accounts = useQuery(accountsQuery);
  const [skipped, setSkipped] = useState(false);
  const [unlinking, setUnlinking] = useState<Account | null>(null);

  const begin = useUserMutation({
    mutationFn: async (
      { site, username }: { site: Site; username?: string },
      owner,
    ) => {
      if (username !== undefined) await linkAccount(site, username, owner);
      return startSync(site, owner).catch(async (error: unknown) => {
        if (!(error instanceof ApiError) || error.code !== ALREADY_RUNNING) {
          throw error;
        }
        assertShown(owner);
        const running = await queryClient.fetchQuery({
          ...latestSyncQuery,
          queryFn: () => latestSync(owner),
          staleTime: 0,
        });
        if (running?.site === site && isRunning(running)) return running;
        throw error;
      });
    },
    onSuccess: (sync) =>
      queryClient.setQueryData(latestSyncQuery.queryKey, sync),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: accountsQuery.queryKey }),
  });

  const unlink = useUserMutation({
    mutationFn: unlinkAccount,
    onSettled: async () => {
      setUnlinking(null);
      await queryClient.invalidateQueries({ queryKey: accountsQuery.queryKey });
    },
  });

  const save = useUserMutation({
    mutationFn: saveGoal,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: goalsQuery.queryKey });
      await navigate({ to: "/games" });
    },
  });

  if (accounts.isPending) {
    return (
      <>
        <PageHeading>Welcome</PageHeading>
        <p role="status">Loading...</p>
      </>
    );
  }
  if (accounts.isError) {
    return (
      <>
        <PageHeading>Welcome</PageHeading>
        <FailureNotice
          error={accounts.error}
          onRetry={() => void accounts.refetch()}
        />
      </>
    );
  }

  const account = accounts.data[0];

  if (!account && !skipped) {
    return (
      <>
        <PageHeading>Welcome</PageHeading>
        <StepHeading>Step 1 of 2: Link your games</StepHeading>
        <LinkForm
          submitLabel="Link and import"
          pendingLabel="Linking..."
          pending={begin.isPending}
          error={begin.error}
          onLink={(values) => begin.mutate(values)}
        >
          <Button
            type="button"
            variant="ghost"
            onClick={() => setSkipped(true)}
          >
            Skip for now
          </Button>
        </LinkForm>
      </>
    );
  }

  return (
    <>
      <PageHeading>Welcome</PageHeading>
      <StepHeading>Step 2 of 2: Set a goal</StepHeading>
      {account && (
        <div className="mb-4">
          <ImportLine
            account={account}
            starting={begin.isPending}
            startError={begin.error}
            onStart={() => begin.mutate({ site: account.site })}
            onChangeUsername={() =>
              account.last_synced_at === null
                ? unlink.mutate(account.site)
                : setUnlinking(account)
            }
          />
          {unlink.error && !unlinking && <FailureNotice error={unlink.error} />}
        </div>
      )}
      <UnlinkDialog
        account={unlinking}
        pending={unlink.isPending}
        onConfirm={(linked) => unlink.mutate(linked.site)}
        onClose={() => setUnlinking(null)}
      />
      <GoalForm
        defaults={{ site: account?.site ?? "chesscom", time_class: "rapid" }}
        submitLabel="Save and see my games"
        pendingLabel="Saving..."
        pending={save.isPending}
        error={save.error}
        onSave={(goal) => save.mutate(goal)}
      />
    </>
  );
}
