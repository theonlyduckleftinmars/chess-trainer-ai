import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { dayOf } from "@/games/describe";
import { accountsQuery, setAutoSync, type Account } from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";
import { siteNames } from "@/lib/vocab";

const REVIEWS_PER_DAY = 10;

function stateLine(account: Account, saving: boolean) {
  if (saving) return "Saving...";
  if (!account.auto_sync_until) return "";
  const day = dayOf(account.auto_sync_until);
  return Date.parse(account.auto_sync_until) > Date.now()
    ? `On until ${day}`
    : `Ended on ${day}`;
}

export function AutoSyncLine({ account }: { account: Account }) {
  const queryClient = useQueryClient();
  const detail = useId();
  const site = siteNames[account.site];
  const [asked, setAsked] = useState<boolean | null>(null);
  const toggle = useUserMutation({
    mutationFn: ({ on }: { on: boolean }, owner) =>
      setAutoSync(account.site, on, owner),
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: accountsQuery.queryKey });
      setAsked(null);
    },
  });
  const active =
    !!account.auto_sync_until &&
    Date.parse(account.auto_sync_until) > Date.now();
  const checked = asked ?? active;

  return (
    <div className="grid gap-1">
      <label className="flex min-h-11 items-center gap-3 font-semibold">
        <input
          type="checkbox"
          checked={checked}
          aria-label={`Sync new games once a day on ${site}`}
          aria-describedby={detail}
          className="size-5 shrink-0 accent-spot focus-visible:outline-2 focus-visible:outline-offset-2"
          onChange={(event) => {
            if (asked !== null) return;
            setAsked(event.target.checked);
            toggle.mutate({ on: event.target.checked });
          }}
        />
        Sync new games once a day
      </label>
      <div id={detail} className="pl-8 text-sm">
        <p role="status" className="not-empty:mb-1">
          {stateLine(account, asked !== null)}
        </p>
        <p className="text-muted-foreground">
          {`Once a day we ask ${site} for new games from ${account.username} and review up to ${REVIEWS_PER_DAY} of them, inside your daily review limit.`}
        </p>
      </div>
      {toggle.error && <FailureNotice error={toggle.error} />}
    </div>
  );
}
