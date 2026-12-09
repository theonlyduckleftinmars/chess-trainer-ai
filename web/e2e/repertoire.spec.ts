import { expect, test, type Page } from "@playwright/test";
import { answerApi, API_ORIGIN } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { answerAuth, seed, signInAs } from "./signedIn";

const noRows = { openings: [], left_out: 0 };
const row = {
  opening: "Sicilian Defense",
  games: 10,
  wins: 6,
  draws: 1,
  losses: 3,
  left_book_first: 0.4,
  average_exit_ply: 11.6,
};
const repertoire = {
  untagged_games: 2,
  white: { openings: [row], left_out: 3 },
  black: noRows,
};
const game = {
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
  opening: { eco: "B90", name: "Sicilian Defense: Najdorf Variation" },
  counts: null,
};

async function openRepertoire(page: Page) {
  const asked: string[] = [];
  page.on("request", (request) => {
    if (request.url().startsWith(API_ORIGIN)) {
      asked.push(request.url().slice(API_ORIGIN.length));
    }
  });
  await answerApi(page, {
    "GET /repertoire": (_body, _token, url) => ({
      data:
        url.searchParams.get("site") === "lichess"
          ? { ...repertoire, untagged_games: 0, white: noRows }
          : repertoire,
    }),
    "GET /chess-accounts": {
      data: [
        { site: "chesscom", username: "rook_roller", last_synced_at: null },
      ],
    },
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: null },
    "GET /games": { data: [game], meta: { next_cursor: null } },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/repertoire");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Your repertoire",
  );
  return asked;
}

test("the repertoire page filters and opens a filtered game list under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const asked = await openRepertoire(page);

  await expect(page.getByRole("table", { name: "As White" })).toBeVisible();
  await expect(
    page.getByText("2 games aren't labelled yet. Press Sync."),
  ).toBeVisible();
  await expect(page.getByText("3 more openings aren't shown.")).toBeVisible();
  await expect(page.getByText("No games as Black.")).toBeVisible();

  await page.getByLabel("Site").selectOption("lichess");
  await expect(page.getByText("No games match these filters.")).toBeVisible();
  expect(new URL(page.url()).searchParams.get("site")).toBe("lichess");
  await page.getByLabel("Site").selectOption("");
  await page.getByRole("link", { name: "Sicilian Defense" }).click();

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Your games",
  );
  await expect(
    page.getByText("Filtered by: Sicilian Defense, as White"),
  ).toBeVisible();
  expect(asked).toContain("/games?opening=Sicilian+Defense&color=white");
  await expectNoViolations(page, violations);
});

test("on a phone the repertoire fits the page and its links are big enough to press", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await openRepertoire(page);

  const link = page.getByRole("link", { name: "Sicilian Defense" });
  await expect(link).toBeVisible();
  const box = await link.boundingBox();
  expect(box?.height).toBeGreaterThanOrEqual(44);
  const widths = await page.evaluate(() => ({
    page: document.documentElement.scrollWidth,
    window: window.innerWidth,
  }));
  expect(widths.page).toBeLessThanOrEqual(widths.window);
});
