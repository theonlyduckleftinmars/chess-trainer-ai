import { screen, waitFor } from "@testing-library/react";
import { aGoal, fakeServer, reply } from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";

export type Handlers = Parameters<typeof fakeServer>[0];

const ids = [1, 2, 3, 4].map(
  (n) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
);

const flagged = (inaccuracy: number, mistake: number, blunder: number) => ({
  inaccuracy,
  mistake,
  blunder,
});

export function aWeaknesses(overrides: Record<string, unknown> = {}) {
  return {
    games: 37,
    phases: [
      { phase: "opening", your_moves: 360, flagged: flagged(2, 1, 0) },
      { phase: "middlegame", your_moves: 744, flagged: flagged(9, 12, 5) },
      { phase: "endgame", your_moves: 0, flagged: flagged(0, 0, 0) },
    ],
    types: [
      {
        type: "left_piece",
        flagged: flagged(4, 6, 3),
        also_at_goal: 2,
        rare_at_goal: 8,
        unknown_at_goal: 3,
        examples: [
          { game_id: ids[0], half_move: 27 },
          { game_id: ids[1], half_move: 14 },
          { game_id: ids[2], half_move: 62 },
        ],
      },
      {
        type: "missed_mate",
        flagged: flagged(0, 1, 2),
        also_at_goal: 0,
        rare_at_goal: 3,
        unknown_at_goal: 0,
        examples: [{ game_id: ids[3], half_move: 40 }],
      },
    ],
    goals: [aGoal()],
    ...overrides,
  };
}

export const gameIds = ids;

export function weaknessesBackend(overrides: Handlers = {}) {
  return fakeServer({
    "GET /weaknesses": () => reply(aWeaknesses()),
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([aGoal()]),
    ...overrides,
  });
}

export async function openWeaknesses(path = "/weaknesses") {
  const router = await renderAt(path, session);
  await waitFor(() => {
    if (screen.queryByText(/^Loading/)) throw new Error("still loading");
  });
  return router;
}

export function askedFor(server: ReturnType<typeof fakeServer>) {
  return server.calls
    .filter((call) => call.key === "GET /weaknesses")
    .map((call) => Object.fromEntries(call.url.searchParams));
}
