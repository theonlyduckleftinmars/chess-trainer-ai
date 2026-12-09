import { useQueryClient } from "@tanstack/react-query";
import { markQueuedInList, REVIEW_LIMIT_REACHED } from "@/games/useReview";
import { ApiError, assertShown } from "@/lib/api";
import { gameQuery, startReview } from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";

const QUEUED = { analysis_status: "queued", analysis_error: null } as const;

export function useStartReview(gameId: string, onLimitReached: () => void) {
  const queryClient = useQueryClient();
  const { queryKey } = gameQuery(gameId);

  return useUserMutation({
    mutationFn: (_: void, owner) =>
      startReview(gameId, owner).catch((error: unknown) => {
        assertShown(owner);
        if (error instanceof ApiError && error.code === REVIEW_LIMIT_REACHED) {
          onLimitReached();
        } else void queryClient.invalidateQueries({ queryKey });
        throw error;
      }),
    onSuccess: async () => {
      await queryClient.cancelQueries({ queryKey });
      queryClient.setQueryData(
        queryKey,
        (game) => game && { ...game, ...QUEUED },
      );
      await markQueuedInList(queryClient, gameId);
    },
  });
}
