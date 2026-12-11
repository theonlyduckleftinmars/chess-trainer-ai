import { useQueryClient } from "@tanstack/react-query";
import { useLoaderData, useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { currentUserId } from "@/auth/session";
import { PageHeading } from "@/components/PageHeading";
import { accountsQuery } from "@/lib/endpoints";
import { finishOnce, VERIFIED } from "./lichessReturn";

export function LichessReturnPage() {
  const first = useLoaderData({ from: "/signed-in/settings/lichess" });
  const [returned] = useState(first);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  useEffect(() => {
    const owner = currentUserId();
    if (typeof owner !== "string") return;
    let active = true;
    void finishOnce(returned, owner).then(async (result) => {
      if (!active) return;
      if (result === VERIFIED) {
        await queryClient.refetchQueries({ queryKey: accountsQuery.queryKey });
      }
      if (!active) return;
      await navigate({
        to: "/settings",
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
      <p role="status" className="text-muted-foreground">
        Checking with Lichess...
      </p>
    </div>
  );
}
