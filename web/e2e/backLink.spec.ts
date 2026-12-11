import { expect, test, type Page } from "@playwright/test";
import review from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { detail, answerBotGames } from "./botGamesData";
import { gamesMeta } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

async function open(page: Page, address: string) {
  await answerBotGames(page, {
    detail,
    extra: {
      [`GET /games/${review.id}`]: { data: review },
      "GET /chess-accounts": { data: [] },
      "GET /syncs/latest": { data: null },
      "GET /games": { data: [], meta: gamesMeta({ total: 0 }) },
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(address);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

const backLink = (page: Page, name: string) =>
  page.getByRole("main").getByRole("link", { name });

test("the back links are never marked as the current page, and the top bar keeps its mark on the games page", async ({
  page,
}) => {
  await open(page, `/games/${review.id}`);
  const toGames = backLink(page, "Games");
  await expect(toGames).toBeVisible();
  await expect(toGames).not.toHaveAttribute("aria-current");
  await expect(toGames).not.toHaveAttribute("data-status");

  await page.goto(`/bot-games/${detail.id}`);
  const toBotGames = backLink(page, "Bot games");
  await expect(toBotGames).toBeVisible();
  await expect(toBotGames).not.toHaveAttribute("aria-current");
  await expect(toBotGames).not.toHaveAttribute("data-status");

  await page.goto("/games");
  await expect(
    page
      .getByRole("navigation", { name: "Main" })
      .getByRole("link", { name: "Games" }),
  ).toHaveAttribute("aria-current", "page");
});
