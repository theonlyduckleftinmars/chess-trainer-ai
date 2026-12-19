import { expect, test, type Locator, type Page } from "@playwright/test";
import { answerApi, API_ORIGIN } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import {
  answerRepertoire,
  bothSides,
  repertoire,
  widestNames,
} from "./repertoireData";
import { answerAuth, seed, signInAs } from "./signedIn";

async function openRepertoire(
  page: Page,
  data: unknown = repertoire,
  failing?: () => boolean,
) {
  const asked: string[] = [];
  page.on("request", (request) => {
    if (request.url().startsWith(API_ORIGIN)) {
      asked.push(request.url().slice(API_ORIGIN.length));
    }
  });
  await answerRepertoire(page, data, failing);
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/repertoire");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Your repertoire",
  );
  await expectReadable(page.locator("body"));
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
  await expect(
    page.getByText("12 more openings with fewer games aren't shown."),
  ).toBeVisible();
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
    page.getByText("Filtered by: Sicilian Defense, playing White"),
  ).toBeVisible();
  expect(asked).toContain(
    "/games?opening=Sicilian+Defense&color=white&page=1&limit=7",
  );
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
  const table = page.locator('[data-slot="table-container"]').first();
  const fits = await table.evaluate(
    (node) => node.scrollWidth <= node.clientWidth,
  );
  expect(fits).toBe(true);
  const widths = await page.evaluate(() => ({
    page: document.documentElement.scrollWidth,
    window: window.innerWidth,
  }));
  expect(widths.page).toBeLessThanOrEqual(widths.window);
});

for (const width of [320, 360]) {
  test(`at ${width} pixels the table shows the widest opening names with the widest figures, and neither it nor the page scrolls sideways`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await openRepertoire(page, widestNames);

    const fits = await page.evaluate(() => {
      const table = document.querySelector('[data-slot="table-container"]');
      return {
        table: !!table && table.scrollWidth <= table.clientWidth,
        page: document.documentElement.scrollWidth <= window.innerWidth,
      };
    });
    expect(fits).toEqual({ table: true, page: true });
  });
}

test("a row washes with the spot tint under the pointer", async ({ page }) => {
  await openRepertoire(page);

  const row = page.getByRole("row", { name: /^Sicilian Defense/ });
  const background = () =>
    row.evaluate((node) => getComputedStyle(node).backgroundColor);
  const before = await background();
  await row.hover();
  await expectReadable(page.locator("main"));

  expect(await background()).not.toBe(before);
});

test("the head row stays plain under the pointer", async ({ page }) => {
  await openRepertoire(page);

  const head = page.locator("thead tr").first();
  const background = () =>
    head.evaluate((node) => getComputedStyle(node).backgroundColor);
  const before = await background();
  await head.hover();
  await expectReadable(page.locator("main"));

  expect(await background()).toBe(before);
});

const failed = { status: 503, data: null, error: "service_unavailable" };
const nothing = {
  untagged_games: 0,
  left_out: { white: 0, black: 0 },
  white: [],
  black: [],
};

for (const [state, answer, text] of [
  ["populated", { data: repertoire }, "Sicilian Defense"],
  ["failed", failed, "Request ID: req-e2e"],
  ["empty", { data: nothing }, "There are no games to show yet."],
  [
    "unlabelled",
    { data: { ...nothing, untagged_games: 3 } },
    "3 games aren't labelled",
  ],
] as const) {
  for (const width of [375, 1280]) {
    test(`the ${state} repertoire is readable and every button, select and link is 44 pixels tall at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 800 });
      await answerApi(page, {
        "GET /repertoire": answer,
        "GET /chess-accounts": { data: [] },
        "GET /goals": { data: [] },
      });
      await answerAuth(page, signInAs("a"));
      await seed(page, "a");
      await page.goto("/repertoire");

      await expect(page.getByText(text).first()).toBeVisible();
      await expectReadable(page.locator("main"));
      const targets = page.getByRole("main").locator("a, button, select");
      for (const target of await targets.all()) {
        expect((await target.boundingBox())?.height).toBeGreaterThanOrEqual(44);
      }
    });
  }
}

for (const width of [320, 1280]) {
  test(`a failed refetch keeps the results and sets its notice apart from them, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    let failing = false;
    await openRepertoire(page, repertoire, () => failing);
    await expect(page.getByRole("table", { name: "As White" })).toBeVisible();

    failing = true;
    await page.evaluate(() =>
      window.dispatchEvent(new Event("visibilitychange")),
    );

    const alert = page.getByRole("alert");
    await expect(alert).toContainText("Request ID: req-e2e");
    await expect(page.getByRole("table", { name: "As White" })).toBeVisible();
    const notice = await alert.boundingBox();
    const results = await page
      .getByText("2 games aren't labelled yet. Press Sync.")
      .boundingBox();
    if (!notice || !results)
      throw new Error("the notice or the results are missing");
    expect(results.y - (notice.y + notice.height)).toBeGreaterThanOrEqual(24);
    await expectReadable(page.locator("main"));
  });
}

test("each table's scroll box is a named region that the keyboard reaches before its links", async ({
  page,
}) => {
  await openRepertoire(page);

  await page.getByRole("link", { name: "Go to your games" }).focus();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("region", { name: "As White" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Sicilian Defense" }),
  ).toBeFocused();
});

function fillLuminance(mark: Locator) {
  return mark.evaluate((node) => {
    const context = document
      .createElement("canvas")
      .getContext("2d", { willReadFrequently: true });
    if (!context) throw new Error("no canvas to resolve colours with");
    const resolve = (css: string) => {
      context.clearRect(0, 0, 1, 1);
      context.fillStyle = css;
      context.fillRect(0, 0, 1, 1);
      return context.getImageData(0, 0, 1, 1).data;
    };
    const own = resolve(getComputedStyle(node).backgroundColor);
    const [r, g, b] =
      own[3] > 0
        ? own
        : resolve(getComputedStyle(document.body).backgroundColor);
    const [lr, lg, lb] = [r, g, b].map((channel) => {
      const value = channel / 255;
      return value <= 0.04045
        ? value / 12.92
        : ((value + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
  });
}

test("the White side mark is lighter than the Black one in either colour scheme", async ({
  page,
}) => {
  await openRepertoire(page, bothSides);

  const mark = (name: string) =>
    page
      .getByRole("heading", { level: 2, name })
      .locator("[aria-hidden='true']");
  const white = await fillLuminance(mark("As White"));
  const black = await fillLuminance(mark("As Black"));

  expect(white - black).toBeGreaterThan(0.5);
});
