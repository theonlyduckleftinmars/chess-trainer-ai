import { useQueryClient } from "@tanstack/react-query";
import { useLoaderData, useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { currentUserId } from "@/auth/session";
import { PageHeading } from "@/components/PageHeading";
import { onboardingUnfinished, settleReturn } from "./lichessReturn";

export function LichessReturnPage() {
  const first = useLoaderData({ from: "/signed-in/settings/lichess" });
  const [returned] = useState(first);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  useEffect(() => {
    const owner = currentUserId();
    if (typeof owner !== "string") return;
    let active = true;
    void settleReturn(returned, owner, queryClient).then(async (result) => {
      if (!active) return;
      const onboarding = await onboardingUnfinished(queryClient);
      if (!active) return;
      await navigate({
        to: onboarding ? "/welcome" : "/settings",
        replace: true,
        state: { lichessVerify: result },
      });
    });
    return () => {
      active = false;
    };
  }, [returned, navigate, queryClient]);

  return (
    <div className="max-w-xl">
      <PageHeading>Verifying your Lichess account</PageHeading>
      <p role="status" className="text-muted">
        Checking with Lichess...
      </p>
    </div>
  );
}
