import { ApiError, assertShown } from "@/lib/api";
import {
  attemptPuzzle,
  type Attempt,
  type Checked,
  type Puzzle,
} from "@/lib/puzzles";
import { useUserMutation } from "@/lib/userMutation";

const STALE = new Set([
  "not_found",
  "not_flagged",
  "illegal_move",
  "invalid_request",
]);

export function useAttempt(
  puzzle: Puzzle,
  onChecked: (checked: Checked, attempt: Attempt) => void,
  onStale: () => void,
) {
  return useUserMutation({
    mutationKey: ["puzzle-attempt", puzzle.game_id, puzzle.half_move],
    mutationFn: (attempt: Attempt, owner) =>
      attemptPuzzle(puzzle, attempt, owner).catch((error: unknown) => {
        assertShown(owner);
        if (error instanceof ApiError && STALE.has(error.code)) onStale();
        throw error;
      }),
    onSuccess: onChecked,
  });
}
