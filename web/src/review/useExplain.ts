import { useQueryClient } from "@tanstack/react-query";
import { ApiError, assertShown } from "@/lib/api";
import {
  explainMove,
  gameQuery,
  type Explanation,
  type GameDetail,
} from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";

const STALE_MOVE = new Set(["not_found", "not_flagged"]);

function withExplanation(game: GameDetail, answer: Explanation): GameDetail {
  return {
    ...game,
    flagged: game.flagged.map((move) =>
      move.half_move === answer.half_move
        ? { ...move, llm_explanation: answer.text }
        : move,
    ),
  };
}

export function useExplain(gameId: string, halfMove: number) {
  const queryClient = useQueryClient();
  const { queryKey } = gameQuery(gameId);

  return useUserMutation({
    mutationFn: (_: void, owner) =>
      explainMove(gameId, halfMove, owner).catch((error: unknown) => {
        assertShown(owner);
        if (error instanceof ApiError && STALE_MOVE.has(error.code)) {
          void queryClient.invalidateQueries({ queryKey });
        }
        throw error;
      }),
    onSuccess: async (answer) => {
      if (answer.source !== "llm") return;
      await queryClient.cancelQueries({ queryKey });
      queryClient.setQueryData(
        queryKey,
        (game) => game && withExplanation(game, answer),
      );
    },
  });
}
