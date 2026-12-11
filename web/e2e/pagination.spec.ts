import { expect, test, type Page } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { expectLittleShift } from "./layoutShift";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { answerAuth, seed, signInAs } from "./signedIn";

const PAGE_SIZE = 20;
const TOTAL = 500;
const LAST = TOTAL / PAGE_SIZE;
const MIN_TARGET = 44;
const SLOW_ANSWER_MS = 700;
const FONT_DELAY_MS = 400;
const WIDTHS = [320, 375, 1280];

const gameId = (n: number) =>
  `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

function gamesOnPage(pageNumber: number) {
  return Array.from({ length: PAGE_SIZE }, (_, index) => {
    const n = pageNumber * 1000 + index;
    return {
      id: gameId(n),
      site: "chesscom",
      external_id: `live-${n}`,
      played_at: "2026-12-07T12:00:00Z",
      time_class: "rapid",
      user_color: "white",
      result: "win",
      user_rating: 850,
      opponent_rating: 872,
      analysis_status: "none",
      analysis_error: null,
      counts: null,
      opening: null,
    };
  });
}

async function answerGames(page: Page, delayMs = 0) {
  await answerApi(
    page,
    {
      "GET /chess-accounts": {
        data: [
          {
            site: "chesscom",
            username: "rook_roller",
            last_synced_at: "2026-12-08T10:00:00Z",
          },
        ],
      },
      "GET /goals": {
        data: [
          {
            site: "chesscom",
            time_class: "rapid",
            current_rating: 850,
            goal_rating: 1000,
          },
        ],
      },
      "GET /syncs/latest": { data: null },
      "GET /games": (_body, _token, url) => {
        const asked = Number(url.searchParams.get("page"));
        const inRange = asked >= 1 && asked <= LAST;
        return {
          data: inRange ? gamesOnPage(asked) : [],
          meta: gamesMeta({ page: asked, total: TOTAL }),
        };
      },
    },
    { delayMs },
  );
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
}

async function openGames(
  page: Page,
  address = "/games",
  size = { width: 1280, height: 900 },
) {
  await page.setViewportSize(size);
  await answerGames(page);
  await page.goto(address);
}

const placeOf = (page: Page) =>
  page
    .getByRole("navigation", { name: "Pages of your games" })
    .evaluate((node) => {
      const box = node.getBoundingClientRect();
      return [box.left, box.top + scrollY, box.width, box.height];
    });

const next = (page: Page) =>
  page.getByRole("link", { name: "Go to next page" });
const previous = (page: Page) =>
  page.getByRole("link", { name: "Go to previous page" });
const pager = (page: Page) =>
  page.getByRole("navigation", { name: "Pages of your games" });
const rows = (page: Page) =>
  page
    .getByRole("region", { name: "Games" })
    .getByRole("list")
    .first()
    .getByRole("listitem");
const rowLinks = (page: Page) =>
  rows(page).getByRole("link", { name: /^Won as White/ });

async function expectPageOf(page: Page, pageNumber: number) {
  await expect(pager(page)).toContainText(`Page ${pageNumber} of ${LAST}`);
  await expect(rowLinks(page).first()).toHaveAttribute(
    "href",
    `/games/${gameId(pageNumber * 1000)}`,
  );
  await expect(rowLinks(page)).toHaveCount(PAGE_SIZE);
  await expect(rows(page)).toHaveCount(PAGE_SIZE);
}

test("the pager works from the keyboard: Next and Previous move the focus to the first row and the address follows", async ({
  page,
}) => {
  await openGames(page);
  await expectPageOf(page, 1);
  await expect(page.getByText("Loading your games...")).toBeHidden();

  await next(page).focus();
  await page.keyboard.press("Enter");

  await expect(page).toHaveURL(/\/games\?page=2$/);
  await expectPageOf(page, 2);
  await expect(rowLinks(page).first()).toBeFocused();

  await previous(page).focus();
  await page.keyboard.press("Enter");

  await expect(page).toHaveURL(/\/games$/);
  await expectPageOf(page, 1);
  await expect(rowLinks(page).first()).toBeFocused();
  await expect(previous(page)).toHaveAttribute("aria-disabled", "true");
  await expect(previous(page)).not.toHaveAttribute("href");
});

test("a page address opens its page, the back button and the forward button walk the pages, and a bad address opens page 1", async ({
  page,
}) => {
  await openGames(page, "/games?page=3");
  await expectPageOf(page, 3);
  await expect(rowLinks(page).first()).not.toBeFocused();

  await next(page).click();
  await expect(page).toHaveURL(/page=4$/);
  await expectPageOf(page, 4);
  await page.goBack();
  await expect(page).toHaveURL(/page=3$/);
  await expectPageOf(page, 3);
  await page.goForward();
  await expect(page).toHaveURL(/page=4$/);
  await expectPageOf(page, 4);
  await page.reload();
  await expectPageOf(page, 4);

  await page.goto("/games?page=abc");
  await expectPageOf(page, 1);
  await page.goto("/games?page=0");
  await expectPageOf(page, 1);
});

test("a page past the end says so and offers the last page", async ({
  page,
}) => {
  await openGames(page, "/games?page=30");

  await expect(page.getByText("There's no page 30.")).toBeVisible();
  await expect(pager(page)).toHaveCount(0);
  await page.getByRole("link", { name: `Go to page ${LAST}` }).click();

  await expectPageOf(page, LAST);
  await expect(next(page)).toHaveAttribute("aria-disabled", "true");
  await expect(next(page)).not.toHaveAttribute("href");
});

test("neither Previous nor Next is ever marked as the current page", async ({
  page,
}) => {
  await openGames(page);
  for (const address of ["/games", "/games?page=2", `/games?page=${LAST}`]) {
    await page.goto(address);
    await expect(pager(page)).toBeVisible();
    await expect(pager(page).locator("[aria-current]")).toHaveCount(0);
  }
});

for (const [name, address] of [
  ["the first page", "/games"],
  ["a middle page", "/games?page=12"],
  ["the last page", `/games?page=${LAST}`],
] as const) {
  test(`${name} loads under the content security policy and reads clearly`, async ({
    page,
  }) => {
    const violations = await watchForViolations(page);
    await openGames(page, address);
    await expect(pager(page)).toBeVisible();
    await page.evaluate(() => document.fonts.ready);

    await expectReadable(page.locator("body"));
    await expectNoViolations(page, violations);
  });
}

for (const width of WIDTHS) {
  test(`the page links are 44 pixels tall and wide and nothing scrolls sideways, on the last page and a middle page, at ${width} pixels`, async ({
    page,
  }) => {
    await openGames(page, `/games?page=${LAST}`, { width, height: 800 });
    await expect(pager(page)).toBeVisible();

    for (const address of [`/games?page=${LAST}`, "/games?page=12"]) {
      await page.goto(address);
      await expect(pager(page)).toBeVisible();
      for (const link of [previous(page), next(page)]) {
        const box = await link.boundingBox();
        expect(box?.height).toBeGreaterThanOrEqual(MIN_TARGET);
        expect(box?.width).toBeGreaterThanOrEqual(MIN_TARGET);
      }
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      const text = await pager(page)
        .getByText(/^Page \d+ of \d+$/)
        .boundingBox();
      const view = page.viewportSize();
      expect(
        text && view && text.x >= 0 && text.x + text.width <= view.width,
      ).toBe(true);
    }
  });
}

for (const width of [375, 1280]) {
  test(`the pager holds its place and the page moves by 0.1 at most when a slow answer arrives and when the next page replaces the rows, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.route("**/*.woff2", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, FONT_DELAY_MS));
      await route.fallback();
    });
    await answerGames(page, SLOW_ANSWER_MS);
    await page.goto("/games?page=2");
    await expectPageOf(page, 2);
    await page.waitForFunction(() =>
      [...document.fonts].some(
        (face) => /^"?Archivo"?$/.test(face.family) && face.status === "loaded",
      ),
    );
    await expectLittleShift(page);

    const before = await placeOf(page);
    const asked = await page.evaluate(() => performance.now());
    await next(page).click();
    await expect(page.getByText("Loading page 3...")).toBeAttached();
    await expect(rowLinks(page).first()).toHaveAttribute(
      "href",
      `/games/${gameId(2000)}`,
    );
    expect(await placeOf(page)).toEqual(before);
    await expectPageOf(page, 3);

    expect(await placeOf(page)).toEqual(before);
    await expectLittleShift(page, asked);
  });
}
