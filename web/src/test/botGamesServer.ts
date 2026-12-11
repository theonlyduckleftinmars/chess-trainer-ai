import { screen, waitFor } from "@testing-library/react";
import { aGoal, fakeServer, reply } from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";

export type Handlers = Parameters<typeof fakeServer>[0];

let botGameNumber = 0;

export const SHORT_GAME = ["f2f3", "e7e5", "g2g4", "d8h4"];

export function aBotGame(overrides: Record<string, unknown> = {}) {
  botGameNumber += 1;
  return {
    id: `00000000-0000-4000-8000-${String(botGameNumber + 5000).padStart(12, "0")}`,
    site: "chesscom",
    time_class: "rapid",
    your_color: "white",
    your_source: "rating",
    your_rating: 850,
    goal_rating: 1000,
    same_group: false,
    status: "done",
    error_code: null,
    result: "black",
    ending: "checkmate",
    created_at: "2026-12-10T12:00:00Z",
    updated_at: "2026-12-10T12:00:20Z",
    ...overrides,
  };
}

export function aBotGameWithMoves(overrides: Record<string, unknown> = {}) {
  return { ...aBotGame(overrides), moves: SHORT_GAME, ...overrides };
}

export function botGamesBackend(games: unknown[], overrides: Handlers = {}) {
  return fakeServer({
    "GET /bot-games": () => reply(games),
    "GET /goals": () => reply([aGoal()]),
    ...overrides,
  });
}

export function waitForLoaded() {
  return waitFor(() => {
    if (screen.queryByText(/^Loading/)) throw new Error("still loading");
  });
}

export async function openBotGames() {
  const router = await renderAt("/bot-games", session);
  await waitForLoaded();
  return router;
}

export async function openBotGame(id: string) {
  const router = await renderAt(`/bot-games/${id}`, session);
  await waitForLoaded();
  return router;
}
