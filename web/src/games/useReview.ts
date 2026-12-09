import { useQueryClient } from "@tanstack/react-query";
import { ApiError, assertShown } from "@/lib/api";
import { gamesPageQuery, startReview, type GamesPage } from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";

export const REVIEW_LIMIT_REACHED = "daily_review_limit_reached";

function markQueued(page: GamesPage, gameId: string): GamesPage {
  return {
    ...page,
    games: page.games.map((game) =>
      game.id === gameId
        ? { ...game, analysis_status: "queued", analysis_error: null }
        : game,
    ),
  };
}

export function useReview(
  cursor: string | null,
  gameId: string,
  onLimitReached: () => void,
) {
  const queryClient = useQueryClient();
  const { queryKey } = gamesPageQuery(cursor);

  return useUserMutation({
    mutationFn: (_: void, owner) =>
      startReview(gameId, owner).catch((error: unknown) => {
        assertShown(owner);
        if (error instanceof ApiError && error.code === REVIEW_LIMIT_REACHED) {
          onLimitReached();
        } else void queryClient.invalidateQueries({ queryKey });
        throw error;
      }),
    onSuccess: () =>
      queryClient.setQueryData(
        queryKey,
        (page) => page && markQueued(page, gameId),
      ),
  });
}
