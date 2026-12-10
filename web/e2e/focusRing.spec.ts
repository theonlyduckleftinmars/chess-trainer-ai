import { expect, test, type Locator, type Page } from "@playwright/test";
import game from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const MIN_CONTRAST = 3;
const MIN_WIDTH = 2;
const NEIGHBOURS = 2;
const REACH = 14;

type Pixel = [number, number, number];

async function readRow(page: Page, clip: Parameters<Page["screenshot"]>[0]) {
  const png = await page.screenshot({ ...clip, animations: "disabled" });
  const scratch = await page.context().newPage();
  try {
    const data = await scratch.evaluate(
      (base64) =>
        new Promise<number[]>((resolve, reject) => {
          const image = new Image();
          image.onerror = () =>
            reject(new Error("the screenshot is unreadable"));
          image.onload = () => {
            const canvas = document.createElement("canvas");
            canvas.width = image.width;
            canvas.height = 1;
            const context = canvas.getContext("2d");
            if (!context) return reject(new Error("no canvas"));
            context.drawImage(image, 0, 0);
            resolve(
              Array.from(context.getImageData(0, 0, image.width, 1).data),
            );
          };
          image.src = `data:image/png;base64,${base64}`;
        }),
      png.toString("base64"),
    );
    return Array.from({ length: data.length / 4 }, (_, i): Pixel => [
      data[i * 4],
      data[i * 4 + 1],
      data[i * 4 + 2],
    ]);
  } finally {
    await scratch.close();
  }
}

function luminance(pixel: Pixel) {
  const [r, g, b] = pixel.map((channel) => {
    const value = channel / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: Pixel, b: Pixel) {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

const differs = (a: Pixel, b: Pixel) =>
  Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) > 8;

const bestAgainst = (indicator: Pixel, neighbours: Pixel[]) =>
  Math.max(...neighbours.map((pixel) => contrast(indicator, pixel)));

async function expectFocusRing(page: Page, target: Locator) {
  await target.scrollIntoViewIfNeeded();
  const box = await target.boundingBox();
  if (!box) throw new Error("the button has no size");
  const clip = {
    x: Math.floor(box.x) - REACH,
    y: Math.floor(box.y + box.height / 2),
    width: REACH + 6,
    height: 1,
  };
  const before = await readRow(page, { clip });

  await target.focus();
  await page.keyboard.press("Shift");
  expect(await target.evaluate((el) => el.matches(":focus-visible"))).toBe(
    true,
  );
  const after = await readRow(page, { clip });

  const changed = after.flatMap((pixel, i) =>
    differs(pixel, before[i]) ? [i] : [],
  );
  expect(changed.length).toBeGreaterThanOrEqual(MIN_WIDTH);
  const outer = changed[0];
  const inner = changed[changed.length - 1];
  const indicator = after[Math.floor((outer + inner) / 2)];
  const outside = after.slice(Math.max(0, outer - NEIGHBOURS), outer);
  const inside = after.slice(inner + 1, inner + 1 + NEIGHBOURS);

  expect(bestAgainst(indicator, outside)).toBeGreaterThanOrEqual(MIN_CONTRAST);
  expect(bestAgainst(indicator, inside)).toBeGreaterThanOrEqual(MIN_CONTRAST);
}

test("a keyboard-focused default button shows a ring apart from its fill", async ({
  page,
}) => {
  await page.goto("/sign-in");

  await expectFocusRing(page, page.getByRole("button", { name: "Sign in" }));
});

test("a keyboard-focused destructive button shows a ring apart from its fill", async ({
  page,
}) => {
  await answerApi(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/settings");

  await expectFocusRing(
    page,
    page.getByRole("button", { name: "Delete my account" }),
  );
});

test("the keyboard-focused current move shows a ring apart from its fill", async ({
  page,
}) => {
  await answerApi(page, { [`GET /games/${game.id}`]: { data: game } });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(`/games/${game.id}`);

  await expectFocusRing(page, page.locator("button[aria-current='true']"));
});

function shellControls(page: Page) {
  return page
    .getByRole("banner")
    .or(page.getByRole("contentinfo"))
    .locator("a, button");
}

test("every keyboard-focused link and button in the top bar and footer shows a ring apart from the band", async ({
  page,
}) => {
  await answerApi(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/settings");

  const controls = shellControls(page);
  await expect(controls).toHaveCount(5);
  for (const control of await controls.all()) {
    await expectFocusRing(page, control);
  }
});

test("the top bar's Sign in link shows a ring apart from the band when signed out", async ({
  page,
}) => {
  await page.goto("/sign-in");

  const controls = shellControls(page);
  await expect(controls).toHaveCount(2);
  for (const control of await controls.all()) {
    await expectFocusRing(page, control);
  }
});
