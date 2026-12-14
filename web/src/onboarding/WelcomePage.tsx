import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { GoalForm } from "@/components/GoalForm";
import { LinkForm } from "@/components/LinkForm";
import { FormButton } from "@/components/FormButton";
import { PageHeading } from "@/components/PageHeading";
import { sectionHead, sectionTitle } from "@/components/printStyles";
import { UnlinkDialog } from "@/components/UnlinkDialog";
import {
  accountsQuery,
  gamesKey,
  gamesQuery,
  goalsQuery,
  latestSyncQuery,
  saveGoal,
  STARTING_GOAL_GAMES,
  unlinkAccount,
  type Account,
} from "@/lib/endpoints";
import { takeLandingLink } from "@/lib/landingLink";
import { useShownOnce } from "@/lib/useShownOnce";
import { useBeginImport } from "@/lib/useBeginImport";
import { useUserMutation } from "@/lib/userMutation";
import { cn } from "@/lib/utils";
import { VerifyResult } from "@/settings/VerifyResult";
import { ImportLine } from "./ImportLine";
import { stepHeading, Steps } from "./Steps";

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
      className={cn(sectionHead, sectionTitle, "mb-4 outline-none")}
    >
      {children}
    </h2>
  );
}

export function WelcomePage() {
  return (
    <div className="max-w-xl">
      <Welcome />
    </div>
  );
}

function Welcome() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const accounts = useQuery(accountsQuery);
  const [skipped, setSkipped] = useState(false);
  const [carried, setCarried] = useState(takeLandingLink);
  const [unlinking, setUnlinking] = useState<Account | null>(null);
  const verifyResult = useShownOnce("lichessVerify");
  const account = accounts.data?.[0];
  const sync = useQuery({
    ...latestSyncQuery,
    enabled: account !== undefined,
  });
  const games = useQuery({
    ...gamesQuery({}, 1, STARTING_GOAL_GAMES),
    refetchInterval: false,
    enabled: account !== undefined,
  });

  useEffect(() => {
    void queryClient.invalidateQueries(
      { queryKey: gamesKey },
      { cancelRefetch: false },
    );
  }, [queryClient, sync.data?.status, sync.data?.imported_count]);

  const begin = useBeginImport();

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
      await Promise.all(
        [goalsQuery, accountsQuery].map(({ queryKey }) =>
          queryClient.refetchQueries({ queryKey }),
        ),
      );
      await navigate({ to: "/games" });
    },
  });

  if (accounts.isPending) {
    return (
      <>
        <PageHeading>Welcome</PageHeading>
        <p role="status" className="text-muted">
          Loading...
        </p>
      </>
    );
  }
  const failed = accounts.isError && (
    <FailureNotice
      error={accounts.error}
      onRetry={() => void accounts.refetch()}
    />
  );
  if (accounts.data === undefined) {
    return (
      <>
        <PageHeading>Welcome</PageHeading>
        {failed}
      </>
    );
  }

  const verified = verifyResult && (
    <div className="mb-4">
      <VerifyResult result={verifyResult} />
    </div>
  );

  if (!account && !skipped) {
    return (
      <>
        <PageHeading>Welcome</PageHeading>
        {failed || verified}
        <Steps states={["current", "later", "later"]} />
        <StepHeading>{stepHeading(1)}</StepHeading>
        <LinkForm
          defaults={carried ?? undefined}
          submitLabel="Link and import"
          pendingLabel="Linking..."
          pending={begin.isPending}
          error={begin.error}
          onLink={(values) => {
            setCarried(null);
            begin.mutate(values);
          }}
        >
          <FormButton
            type="button"
            variant="ghost"
            onClick={() => setSkipped(true)}
          >
            Skip for now
          </FormButton>
        </LinkForm>
      </>
    );
  }

  return (
    <>
      <PageHeading>Welcome</PageHeading>
      {failed}
      <Steps states={[account ? "done" : "skipped", "current", "later"]} />
      <StepHeading>{stepHeading(2)}</StepHeading>
      {account && (
        <div className="mb-4">
          {verified}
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
        games={games.data?.games}
        submitLabel="Save and see my games"
        pendingLabel="Saving..."
        pending={save.isPending}
        error={save.error}
        onSave={(goal) => save.mutate(goal)}
      />
    </>
  );
}
