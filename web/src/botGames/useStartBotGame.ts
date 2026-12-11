import { useQueryClient } from "@tanstack/react-query";
import { ApiError, assertShown } from "@/lib/api";
import {
  BOT_GAMES_KEPT,
  botGamesQuery,
  startBotGame,
  type StartBotGame,
} from "@/lib/botGames";
import { goalsQuery } from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";

export const BOT_GAME_LIMIT_REACHED = "daily_bot_game_limit_reached";
const GOAL_NEEDED = "goal_needed";

export function useStartBotGame(onLimitReached: () => void) {
  const queryClient = useQueryClient();
  const { queryKey } = botGamesQuery;

  return useUserMutation({
    mutationFn: (body: StartBotGame, owner) =>
      startBotGame(body, owner).catch((error: unknown) => {
        assertShown(owner);
        if (
          error instanceof ApiError &&
          error.code === BOT_GAME_LIMIT_REACHED
        ) {
          onLimitReached();
        } else {
          void queryClient.invalidateQueries({ queryKey });
          if (error instanceof ApiError && error.code === GOAL_NEEDED) {
            void queryClient.invalidateQueries({
              queryKey: goalsQuery.queryKey,
            });
          }
        }
        throw error;
      }),
    onSuccess: async (game) => {
      await queryClient.cancelQueries({ queryKey });
      queryClient.setQueryData(queryKey, (games) =>
        [game, ...(games ?? []).filter((other) => other.id !== game.id)].slice(
          0,
          BOT_GAMES_KEPT,
        ),
      );
    },
  });
}
