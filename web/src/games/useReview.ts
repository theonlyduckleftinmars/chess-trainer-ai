import {
  useQueryClient,
  type InfiniteData,
  type QueryClient,
} from "@tanstack/react-query";
import { ApiError, assertShown } from "@/lib/api";
import {
  gamesKey,
  startReview,
  type GamesData,
  type GamesPage,
} from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";

export const REVIEW_LIMIT_REACHED = "daily_review_limit_reached";

function markQueued<Param>(
  data: InfiniteData<GamesPage, Param>,
  gameId: string,
): InfiniteData<GamesPage, Param> {
  return {
    ...data,
    pages: data.pages.map((page) => ({
      ...page,
      games: page.games.map((game) =>
        game.id === gameId
          ? { ...game, analysis_status: "queued", analysis_error: null }
          : game,
      ),
    })),
  };
}

export async function markQueuedInList(
  queryClient: QueryClient,
  gameId: string,
) {
  await queryClient.cancelQueries({ queryKey: gamesKey });
  queryClient.setQueriesData<GamesData>(
    { queryKey: gamesKey },
    (data) => data && markQueued(data, gameId),
  );
}

export function useReview(gameId: string, onLimitReached: () => void) {
  const queryClient = useQueryClient();

  return useUserMutation({
    mutationFn: (_: void, owner) =>
      startReview(gameId, owner).catch((error: unknown) => {
        assertShown(owner);
        if (error instanceof ApiError && error.code === REVIEW_LIMIT_REACHED) {
          onLimitReached();
        } else void queryClient.invalidateQueries({ queryKey: gamesKey });
        throw error;
      }),
    onSuccess: () => markQueuedInList(queryClient, gameId),
  });
}
