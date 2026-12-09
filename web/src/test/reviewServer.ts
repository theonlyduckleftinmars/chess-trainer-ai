import { screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { describeGame } from "@/games/describe";
import type { GameDetail } from "@/lib/endpoints";
import {
  aGoal,
  chesscomAccount,
  fakeServer,
  reply,
  type Call,
} from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";
import { reviewedGame } from "@/test/reviewedGame";

export type Handlers = Parameters<typeof fakeServer>[0];

export const REVIEWED_ID = reviewedGame.id;
export const REVIEWED_TITLE = describeGame(reviewedGame);

export function aReviewedGame(overrides: Partial<GameDetail> = {}) {
  return { ...reviewedGame, ...overrides };
}

export function aGameWithoutReview(overrides: Partial<GameDetail> = {}) {
  return aReviewedGame({
    analysis_status: "none",
    analysis_error: null,
    counts: null,
    win_chances: [],
    flagged: [],
    ...overrides,
  });
}

export function reviewBackend(
  game: GameDetail = reviewedGame,
  overrides: Handlers = {},
) {
  return fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([aGoal()]),
    [`GET /games/${game.id}`]: () => reply(game),
    ...overrides,
  });
}

export function prefersReducedMotion(reduce: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: reduce,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

export function callsTo(server: ReturnType<typeof fakeServer>, key: string) {
  return server.calls.filter((call: Call) => call.key === key);
}

export async function renderReview(id = REVIEWED_ID) {
  await import("@/review/ReviewPage");
  prefersReducedMotion(true);
  return renderAt(`/games/${id}`, session);
}

export async function openReview(id = REVIEWED_ID) {
  const router = await renderReview(id);
  await waitFor(
    () => {
      if (screen.queryByText("Loading...")) throw new Error("still loading");
    },
    { timeout: 5000 },
  );
  return router;
}
