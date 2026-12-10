import { screen, waitFor } from "@testing-library/react";
import {
  aGame,
  aGoal,
  chesscomAccount,
  fakeServer,
  page,
  reply,
} from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";

export type Handlers = Parameters<typeof fakeServer>[0];

export function aRepertoireRow(overrides: Record<string, unknown> = {}) {
  return {
    opening: "Sicilian Defense",
    games: 10,
    wins: 6,
    draws: 1,
    losses: 3,
    left_book_first: 0.4,
    average_exit_ply: 11.6,
    ...overrides,
  };
}

export function aRepertoire(overrides: Record<string, unknown> = {}) {
  return {
    untagged_games: 0,
    left_out: { white: 0, black: 0 },
    white: [
      aRepertoireRow(),
      aRepertoireRow({
        opening: "Italian Game",
        games: 4,
        wins: 1,
        draws: 1,
        losses: 2,
        left_book_first: null,
        average_exit_ply: null,
      }),
    ],
    black: [
      aRepertoireRow({
        opening: "Queen's Gambit",
        games: 8,
        wins: 3,
        draws: 2,
        losses: 3,
        left_book_first: 0.5,
        average_exit_ply: 9,
      }),
    ],
    ...overrides,
  };
}

export function repertoireBackend(overrides: Handlers = {}) {
  return fakeServer({
    "GET /repertoire": () => reply(aRepertoire()),
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([aGoal()]),
    "GET /syncs/latest": () => reply(null),
    "GET /games": () => page([aGame()]),
    ...overrides,
  });
}

export async function openRepertoire(path = "/repertoire") {
  const router = await renderAt(path, session);
  await waitFor(() => {
    if (screen.queryByText(/^Loading/)) throw new Error("still loading");
  });
  return router;
}

export function askedFor(server: ReturnType<typeof fakeServer>) {
  return server.calls
    .filter((call) => call.key === "GET /repertoire")
    .map((call) => Object.fromEntries(call.url.searchParams));
}
