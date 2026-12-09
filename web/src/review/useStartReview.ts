import { useMutation, useQueryClient } from "@tanstack/react-query";
import { REVIEW_LIMIT_REACHED } from "@/games/useReview";
import { gameQuery, startReview } from "@/lib/endpoints";

const QUEUED = { analysis_status: "queued", analysis_error: null } as const;

export function useStartReview(gameId: string) {
  const queryClient = useQueryClient();
  const { queryKey } = gameQuery(gameId);

  return useMutation({
    mutationFn: () => startReview(gameId),
    onSuccess: () =>
      queryClient.setQueryData(
        queryKey,
        (game) => game && { ...game, ...QUEUED },
      ),
    onError: (error) => {
      if (error.code !== REVIEW_LIMIT_REACHED) {
        void queryClient.invalidateQueries({ queryKey });
      }
    },
  });
}
