import { act, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { nextStepMessages } from "@/lib/apiMessages";
import type { Game } from "@/lib/endpoints";
import { aGame, failure, page } from "@/test/fakeServer";
import { gamesBackend, openGames } from "@/test/gamesServer";
import { click, clickLink } from "@/test/helpers";
import { nextStepFor } from "./NextStep";
import type { GameList } from "./useGameList";

const MISTAKES = { inaccuracy: 0, mistake: 2, blunder: 1 };
const none = () => aGame();
const done = () => aGame({ analysis_status: "done", counts: MISTAKES });
const running = () => aGame({ analysis_status: "running" });
const failed = () => aGame({ analysis_status: "failed" });

function listOf(games: unknown[], overrides: Partial<GameList> = {}) {
  return {
    rows: games.map((game) => ({ game: game as Game, autoFocus: false })),
    loaded: true,
    changing: false,
    reviewing: 0,
    ...overrides,
  } as GameList;
}

const ask = (
  games: unknown[],
  overrides: {
    list?: Partial<GameList>;
    filter?: object;
    page?: number;
    paused?: boolean;
    reviewsEnded?: number;
  } = {},
) =>
  nextStepFor({
    list: listOf(games, overrides.list),
    filter: overrides.filter ?? {},
    page: overrides.page ?? 1,
    paused: overrides.paused ?? false,
    reviewsEnded: overrides.reviewsEnded ?? 0,
  });

test.each([
  ["games to review and none reviewed", [none(), none()], {}, "review"],
  ["a reviewed game at the limit", [none(), done()], { paused: true }, "limit"],
  [
    "a review that finished during the visit",
    [done(), none()],
    { reviewsEnded: 1 },
    "finished",
  ],
  [
    "a finished review at the limit",
    [done()],
    { reviewsEnded: 1, paused: true },
    "finished",
  ],
] as const)("with %s it says the %s step", (_, games, overrides, step) => {
  expect(ask([...games], overrides)).toBe(nextStepMessages[step]);
});

test.each([
  ["page 2", [none()], { page: 2 }],
  ["a filter", [none()], { filter: { color: "white" } }],
  ["an empty list", [], {}],
  ["a list that has not loaded", [none()], { list: { loaded: false } }],
  ["a page change under way", [none()], { list: { changing: true } }],
  ["a review running", [none()], { list: { reviewing: 1 } }],
  [
    "a review running that follows a finished one",
    [done()],
    {
      list: { reviewing: 1 },
      reviewsEnded: 1,
    },
  ],
  ["a reviewed game and no limit", [done(), none()], {}],
  ["no reviewed game at the limit", [none()], { paused: true }],
  ["only games that cannot be started", [running(), failed()], {}],
  [
    "a failed review beside the one that ended",
    [done(), failed()],
    { reviewsEnded: 1 },
  ],
  ["a finished review but no reviewed game", [failed()], { reviewsEnded: 1 }],
] as const)("with %s it is hidden", (_, games, overrides) => {
  expect(ask([...games], overrides)).toBeNull();
});

test("the line sits after the goal strip and before the list, as plain text with an ink rule", async () => {
  gamesBackend({ "GET /games": () => page([aGame(), aGame()]) });
  await openGames();

  const line = screen.getByText(nextStepMessages.review);

  expect(line.tagName).toBe("P");
  expect(line.hasAttribute("role")).toBe(false);
  expect(line.closest("[aria-live]")).toBeNull();
  expect(line.className).toContain("border-foreground");
  expect(line.previousElementSibling?.textContent).toContain("Goal");
  expect(line.nextElementSibling).toBe(
    screen.getByRole("region", { name: "Games" }),
  );
});

test("a filtered list has no line, and showing every game brings it in", async () => {
  gamesBackend({ "GET /games": () => page([aGame()]) });
  await openGames("/games?color=white");
  expect(screen.queryByText(nextStepMessages.review)).toBeNull();

  clickLink("Show all games");

  await screen.findByText(nextStepMessages.review);
});

test("the line goes when the review limit is reached and a reviewed game is on the page", async () => {
  const game = aGame();
  gamesBackend({
    "GET /games": () => page([game, done()]),
    [`POST /games/${game.id}/analysis`]: () =>
      failure(429, "daily_review_limit_reached"),
  });
  await openGames();
  expect(screen.queryByText(nextStepMessages.limit)).toBeNull();
  expect(screen.queryByText(nextStepMessages.review)).toBeNull();

  click("Review: Won as White, Rapid, 850 vs 872, Dec 7");

  await screen.findByText(nextStepMessages.limit);
});

describe("while a review is polled", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  test("a review that ends while the page is open turns the first step into the finished one", async () => {
    let game = aGame({ analysis_status: "running" });
    gamesBackend({ "GET /games": () => page([game]) });
    await openGames();
    expect(screen.queryByText(nextStepMessages.review)).toBeNull();

    game = { ...game, analysis_status: "done", counts: MISTAKES };
    await act(() => vi.advanceTimersByTimeAsync(3000));

    await waitFor(() =>
      expect(screen.getByText(nextStepMessages.finished)).toBeDefined(),
    );
  });
});
