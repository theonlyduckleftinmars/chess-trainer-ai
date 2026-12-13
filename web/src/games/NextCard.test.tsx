import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Game } from "@/lib/endpoints";
import { aGame, page, reply } from "@/test/fakeServer";
import { gamesBackend, openGames } from "@/test/gamesServer";
import { reviewedGame } from "@/test/reviewedGame";
import { nextGame } from "./NextCard";

const FLAGS = { inaccuracy: 1, mistake: 1, blunder: 1 };
const CLEAN = { inaccuracy: 0, mistake: 0, blunder: 0 };

test("the next game is the first reviewed one with flagged moves", () => {
  const games = [
    aGame({ analysis_status: "none" }),
    aGame({ analysis_status: "queued", counts: FLAGS }),
    aGame({ analysis_status: "done", counts: CLEAN }),
    aGame({ analysis_status: "done", counts: FLAGS }),
    aGame({ analysis_status: "done", counts: { ...FLAGS, blunder: 4 } }),
  ];
  const shown = games as unknown as Game[];

  expect(nextGame(shown)?.id).toBe(games[3].id);
  expect(nextGame([])).toBeUndefined();
  expect(nextGame(shown.slice(0, 3))).toBeUndefined();
});

test("the newest reviewed loss leads the page with its title, its facts, its counts and one way into the review", async () => {
  const game = aGame({
    result: "loss",
    time_class: "blitz",
    user_rating: 1512,
    opponent_rating: 1498,
    played_at: "2026-12-11T12:00:00Z",
    opening: { eco: "C50", name: "Italian Game" },
    analysis_status: "done",
    counts: FLAGS,
  });
  gamesBackend({
    "GET /games": () => page([aGame(), game]),
    [`GET /games/${game.id}`]: () => reply({ ...reviewedGame, ...game }),
  });
  await openGames();

  const card = screen.getByRole("region", {
    name: "Next: the 3 flagged moves in your loss on Dec 11",
  });
  expect(within(card).getByText(/^Lost as White · Blitz · /).textContent).toBe(
    "Lost as White · Blitz · 1512 vs 1498 · Italian Game",
  );
  expect(within(card).getByText("1 inaccuracy")).toBeDefined();
  expect(within(card).getByText("1 mistake")).toBeDefined();
  expect(within(card).getByText("1 blunder")).toBeDefined();
  expect(
    within(card)
      .getByRole("link", { name: "Open the review" })
      .getAttribute("href"),
  ).toBe(`/games/${game.id}`);
});

test("a single flagged move and a win read in the singular", async () => {
  const game = aGame({
    result: "win",
    analysis_status: "done",
    counts: { inaccuracy: 0, mistake: 1, blunder: 0 },
  });
  gamesBackend({ "GET /games": () => page([game]) });
  await openGames();

  expect(
    screen.getByRole("region", {
      name: "Next: the flagged move in your win on Dec 7",
    }),
  ).toBeDefined();
});

test("the thumbnail is a board that assistive technology skips, drawn once the game's moves arrive", async () => {
  const game = aGame({ analysis_status: "done", counts: FLAGS });
  gamesBackend({
    "GET /games": () => page([game]),
    [`GET /games/${game.id}`]: () =>
      reply({ ...reviewedGame, id: game.id, counts: FLAGS }),
  });
  await openGames();

  const card = screen.getByRole("region", { name: /^Next:/ });
  const thumbnail = card.querySelector<HTMLElement>(
    '[aria-hidden="true"][inert]',
  );
  expect(thumbnail).not.toBeNull();
  await waitFor(() =>
    expect(thumbnail?.querySelector('[id$="-board"]')).not.toBeNull(),
  );
});

test("there is no next card without a reviewed game, on a later page, or under a filter", async () => {
  gamesBackend({
    "GET /games": () => page([aGame(), aGame({ analysis_status: "failed" })]),
  });
  await openGames();
  expect(screen.queryByRole("region", { name: /^Next:/ })).toBeNull();
});

test.each(["/games?page=2", "/games?color=white"])(
  "a reviewed game does not lead %s",
  async (path) => {
    gamesBackend({
      "GET /games": () =>
        page([aGame({ analysis_status: "done", counts: FLAGS })], {
          page: 2,
          total: 40,
        }),
    });
    await openGames(path);

    expect(screen.queryByRole("region", { name: /^Next:/ })).toBeNull();
  },
);
