import { screen, waitFor } from "@testing-library/react";
import { setMoveList } from "@/lib/useMoveList";
import { aGoal, fakeServer, reply } from "./fakeServer";
import { renderAt, session } from "./helpers";

export type Handlers = Parameters<typeof fakeServer>[0];

export const ITALIAN =
  "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4";
export const AFTER_E4 =
  "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1";

export const BEST = "d2d3";
export const GAME_MOVE = "f3e5";
export const gameIds = [1, 2, 3].map(
  (n) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
);

export function aPuzzle(overrides: Record<string, unknown> = {}) {
  return {
    game_id: gameIds[0],
    half_move: 7,
    site: "lichess",
    time_class: "blitz",
    played_at: "2026-12-03T18:00:00Z",
    your_color: "white",
    severity: "blunder",
    type: "left_piece",
    phase: "opening",
    fen: ITALIAN,
    previous_move: "f8c5",
    previous_san: "Bc5",
    hint_square: "d2",
    hint_piece: "pawn",
    repeat: false,
    ...overrides,
  };
}

export function aBlackPuzzle(overrides: Record<string, unknown> = {}) {
  return aPuzzle({
    game_id: gameIds[1],
    half_move: 2,
    your_color: "black",
    severity: "mistake",
    type: "other",
    fen: AFTER_E4,
    previous_move: "e2e4",
    previous_san: "e4",
    hint_square: "e7",
    hint_piece: "pawn",
    ...overrides,
  });
}

export function aBatch(
  puzzles: unknown[] = [aPuzzle(), aBlackPuzzle()],
  overrides: Record<string, unknown> = {},
) {
  return {
    puzzles,
    due: 1,
    new: puzzles.length,
    next_due_at: null,
    games: 37,
    ...overrides,
  };
}

export function anAnswer(overrides: Record<string, unknown> = {}) {
  return {
    best_move: BEST,
    best_san: "d3",
    game_move: GAME_MOVE,
    game_san: "Nxe5",
    game_chance_after: 31.4,
    explanation: "Nxe5 left the knight where the queen could take it.",
    human_moves: [
      { san: "Nxe5", uci: GAME_MOVE, pct: 41 },
      { san: "d3", uci: BEST, pct: 22 },
    ],
    human_rating: 1000,
    ...overrides,
  };
}

export function aChecked(overrides: Record<string, unknown> = {}) {
  return {
    result: "solved",
    reason: null,
    chance_before: 62.3,
    chance_after: 62.3,
    reply: null,
    answer: anAnswer(),
    ...overrides,
  };
}

export const wrongGuess = aChecked({
  result: "not_good",
  chance_after: 40.2,
  reply: "Qxe5+",
  answer: null,
});

export const notChecked = (reason: string) =>
  aChecked({
    result: "not_checked",
    reason,
    chance_after: null,
    answer: null,
  });

export const revealed = aChecked({
  result: "revealed",
  chance_after: null,
});

export function puzzlesBackend(overrides: Handlers = {}) {
  return fakeServer({
    "GET /puzzles": () => reply(aBatch()),
    "POST /puzzles/attempts": () => reply(aChecked()),
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([aGoal()]),
    ...overrides,
  });
}

export async function openPuzzles(path = "/puzzles", listed = true) {
  setMoveList(listed);
  const router = await renderAt(path, session);
  await waitFor(() => {
    if (screen.queryByText(/^Loading/)) throw new Error("still loading");
  });
  return router;
}

export const attemptsOf = (server: ReturnType<typeof fakeServer>) =>
  server.calls
    .filter((call) => call.key === "POST /puzzles/attempts")
    .map((call) => call.body);

export const askedFor = (server: ReturnType<typeof fakeServer>) =>
  server.calls
    .filter((call) => call.key === "GET /puzzles")
    .map((call) => Object.fromEntries(call.url.searchParams));
