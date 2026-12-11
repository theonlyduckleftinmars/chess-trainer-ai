import { useQueryClient } from "@tanstack/react-query";
import { ApiError, assertShown } from "@/lib/api";
import {
  accountsQuery,
  isRunning,
  latestSync,
  latestSyncQuery,
  linkAccount,
  needsVerifying,
  startSync,
} from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";
import type { Site } from "@/lib/vocab";

const ALREADY_RUNNING = "sync_already_running";

export type BeginImport = ReturnType<typeof useBeginImport>;

export function useBeginImport() {
  const queryClient = useQueryClient();

  return useUserMutation({
    mutationFn: async (
      { site, username }: { site: Site; username?: string },
      owner,
    ) => {
      if (username !== undefined) {
        const linked = await linkAccount(site, username, owner);
        if (needsVerifying(linked)) return null;
      }
      return startSync(site, owner).catch(async (error: unknown) => {
        if (!(error instanceof ApiError) || error.code !== ALREADY_RUNNING) {
          throw error;
        }
        assertShown(owner);
        const running = await queryClient.fetchQuery({
          ...latestSyncQuery,
          queryFn: ({ signal }) => latestSync(owner, signal),
          staleTime: 0,
        });
        if (running?.site === site && isRunning(running)) return running;
        throw error;
      });
    },
    onSuccess: (sync) => {
      if (sync) queryClient.setQueryData(latestSyncQuery.queryKey, sync);
    },
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: accountsQuery.queryKey }),
  });
}
