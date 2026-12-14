import { expect, type Page } from "@playwright/test";
import review from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi, gamesMeta } from "./fakeApi";
import { answerBotGames, detailWidest, goal } from "./botGamesData";
import { aBatch } from "./puzzlesData";
import { repertoire } from "./repertoireData";
import { answerAuth, seed, signInAs } from "./signedIn";
import { BAR } from "./shell";
import { weaknesses } from "./weaknessesData";

export const LG = 1024;
export { BAR };

const GAME = {
  id: "00000000-0000-4000-8000-000000000001",
  site: "chesscom",
  external_id: "live-1",
  played_at: "2026-12-07T12:00:00Z",
  time_class: "rapid",
  user_color: "white",
  result: "win",
  user_rating: 850,
  opponent_rating: 872,
  analysis_status: "none",
  analysis_error: null,
  counts: null,
  opening: { eco: "C60", name: "Ruy Lopez: Cozio Defense" },
};

const account = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: "2026-12-08T10:00:00Z",
};

export const everything = {
  "GET /chess-accounts": { data: [account] },
  "GET /goals": { data: [goal] },
  "GET /syncs/latest": { data: null },
  "GET /games": { data: [GAME], meta: gamesMeta() },
  "GET /weaknesses": { data: weaknesses },
  "GET /repertoire": { data: repertoire },
  "GET /puzzles": { data: aBatch() },
} satisfies Parameters<typeof answerApi>[1];

export type Size = { width: number; height: number };

export const PAGES = [
  ["the games page", "/games", "Your games"],
  ["the practice puzzles page", "/puzzles", "Practice puzzles"],
  ["the weak spots page", "/weaknesses", "Your weak spots"],
  ["the bot games page", "/bot-games", "Bot games"],
  ["the repertoire page", "/repertoire", "Your repertoire"],
  ["the settings page", "/settings", "Settings"],
  ["a reviewed game", `/games/${review.id}`, null],
  ["a bot game", `/bot-games/${detailWidest.id}`, null],
] as const;

export async function signIn(page: Page, size: Size) {
  await page.setViewportSize(size);
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
}

export async function answerEverything(page: Page) {
  await answerBotGames(page, {
    detail: detailWidest,
    extra: {
      ...everything,
      [`GET /games/${review.id}`]: { data: review },
    },
  });
}

export async function openAt(page: Page, path: string, size: Size) {
  await signIn(page, size);
  await answerEverything(page);
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText(/^Loading/)).toHaveCount(0);
  await page.evaluate(() => document.fonts.ready);
}

export const bar = (page: Page) => page.locator(BAR);
export const mainNav = (page: Page) =>
  page.getByRole("navigation", { name: "Main" });
export const more = (page: Page) =>
  bar(page).getByRole("button", { name: /^More/ });

export async function barTop(page: Page) {
  const box = await bar(page).boundingBox();
  if (!box) throw new Error("the bottom bar is not shown");
  return box.y;
}
