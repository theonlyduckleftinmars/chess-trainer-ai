import { useMutationState, useQueryClient } from "@tanstack/react-query";
import { ApiError, assertShown, BAD_RESPONSE } from "@/lib/api";
import { explainMove, gameQuery, type GameDetail } from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";

const STALE_MOVE = new Set(["not_found", "not_flagged"]);

function withExplanation(
  game: GameDetail,
  halfMove: number,
  text: string,
): GameDetail {
  return {
    ...game,
    flagged: game.flagged.map((move) =>
      move.half_move === halfMove ? { ...move, llm_explanation: text } : move,
    ),
  };
}

export function useExplain(gameId: string, halfMove: number) {
  const queryClient = useQueryClient();
  const { queryKey } = gameQuery(gameId);
  const mutationKey = ["explain", gameId, halfMove];
  const sent = useMutationState({
    filters: { mutationKey, status: "pending" },
  }).length;

  const ask = useUserMutation({
    mutationKey,
    mutationFn: (_: void, owner) =>
      explainMove(gameId, halfMove, owner)
        .then((answer) => {
          if (answer.half_move !== halfMove) throw new ApiError(BAD_RESPONSE);
          return answer;
        })
        .catch((error: unknown) => {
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
        (game) => game && withExplanation(game, halfMove, answer.text),
      );
    },
  });
  return { ...ask, isPending: sent > 0 };
}
