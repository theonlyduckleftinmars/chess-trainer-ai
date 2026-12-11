import { queryOptions } from "@tanstack/react-query";
import { Chess } from "chess.js";
import { z } from "zod";
import { request } from "./api";
import { humanMoveSchema } from "./endpoints";
import { withParams } from "./gameFilter";
import {
  colors,
  mistakeTypes,
  phases,
  severities,
  sites,
  timeClasses,
} from "./vocab";

export const MAX_WRONG_TRIES = 50;
export const MAX_HINTS = 2;
const MAX_HALF_MOVE = 600;
const MAX_BATCH = 10;

const count = z.number().int().nonnegative();
const square = z.string().regex(/^[a-h][1-8]$/);
const uci = z.string().regex(/^[a-h][1-8][a-h][1-8][qrbn]?$/);
const timestamp = z.iso.datetime({ offset: true });

export function isFen(fen: string) {
  try {
    return new Chess(fen).moves().length > 0;
  } catch {
    return false;
  }
}

export const puzzleFilterSchema = z.object({
  type: z.enum(mistakeTypes).optional().catch(undefined),
  phase: z.enum(phases).optional().catch(undefined),
});

export const puzzleSchema = z.object({
  game_id: z.uuid(),
  half_move: z.number().int().min(1).max(MAX_HALF_MOVE),
  site: z.enum(sites),
  time_class: z.enum(timeClasses),
  played_at: timestamp,
  your_color: z.enum(colors),
  severity: z.enum(severities),
  type: z.enum(mistakeTypes),
  phase: z.enum(phases),
  fen: z.string().refine(isFen),
  previous_move: uci.nullable(),
  previous_san: z.string().nullable(),
  hint_square: square,
  hint_piece: z.enum(["pawn", "knight", "bishop", "rook", "queen", "king"]),
  repeat: z.boolean(),
});

export const puzzlesSchema = z.object({
  puzzles: z.array(puzzleSchema).max(MAX_BATCH),
  due: count,
  new: count,
  next_due_at: timestamp.nullable(),
  games: count,
});

const answerSchema = z.object({
  best_move: uci,
  best_san: z.string(),
  game_move: uci,
  game_san: z.string(),
  game_chance_after: z.number(),
  explanation: z.string(),
  human_moves: z.array(humanMoveSchema).nullable(),
  human_rating: z.number().int().nullable(),
});

export const checkedSchema = z
  .object({
    result: z.enum([
      "solved",
      "game_move",
      "not_good",
      "revealed",
      "not_checked",
    ]),
    reason: z.string().nullable(),
    chance_before: z.number(),
    chance_after: z.number().nullable(),
    reply: z.string().nullable(),
    answer: answerSchema.nullable(),
  })
  .refine(
    (checked) =>
      (checked.result === "solved" || checked.result === "revealed") ===
      (checked.answer !== null),
  );

export type PuzzleFilter = z.infer<typeof puzzleFilterSchema>;
export type Puzzle = z.infer<typeof puzzleSchema>;
export type Puzzles = z.infer<typeof puzzlesSchema>;
export type Checked = z.infer<typeof checkedSchema>;
export type PuzzleAnswer = NonNullable<Checked["answer"]>;

export type Attempt = {
  move: string | null;
  wrongTries: number;
  hints: number;
};

export const puzzlesQuery = (filter: PuzzleFilter, batch: number) =>
  queryOptions({
    queryKey: ["puzzles", filter, batch],
    queryFn: ({ signal }) =>
      request(
        "GET",
        withParams("/puzzles", filter),
        puzzlesSchema,
        undefined,
        undefined,
        signal,
      ),
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });

export const attemptPuzzle = (
  puzzle: Pick<Puzzle, "game_id" | "half_move">,
  attempt: Attempt,
  owner: string,
) =>
  request(
    "POST",
    "/puzzles/attempts",
    checkedSchema,
    {
      game_id: puzzle.game_id,
      half_move: puzzle.half_move,
      move: attempt.move,
      wrong_tries: attempt.wrongTries,
      hints: attempt.hints,
    },
    owner,
  );
