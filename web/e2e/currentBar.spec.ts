import { expect, test, type Page } from "@playwright/test";
import { BAR, LG, mainNav, openAt } from "./tabBarPages";

const WIDE = { width: 1280, height: 800 };
const PHONE = { width: 375, height: 667 };
const WINDOW_MS = 1000;
const BAR_PIXELS = "[data-current-bar]";

type Frame = { left: number; top: number; opacity: number };

function watchBar(page: Page, selector: string) {
  return page.evaluate(
    ([where, ms]) =>
      new Promise<Frame[]>((resolve) => {
        const frames: Frame[] = [];
        const end = performance.now() + (ms as number);
        const tick = () => {
          const bar = document.querySelector(where as string);
          if (bar) {
            const box = bar.getBoundingClientRect();
            frames.push({
              left: Math.round(box.left * 10) / 10,
              top: Math.round(box.top * 10) / 10,
              opacity: Number(getComputedStyle(bar).opacity),
            });
          }
          if (performance.now() < end) requestAnimationFrame(tick);
          else resolve(frames);
        };
        tick();
      }),
    [selector, WINDOW_MS] as const,
  );
}

const distinct = (frames: Frame[], key: "left" | "top") =>
  new Set(frames.map((frame) => frame[key])).size;

async function open(
  page: Page,
  size: { width: number; height: number },
  reduce: boolean,
) {
  if (reduce) await page.emulateMedia({ reducedMotion: "reduce" });
  await openAt(page, "/games", size);
  await page.waitForLoadState("networkidle");
}

const topLink = (page: Page, name: string) =>
  mainNav(page).getByRole("link", { name, exact: true });
const tabLink = (page: Page, name: string) =>
  page.locator(BAR).getByRole("link", { name, exact: true });

test.describe("the top bar", () => {
  test("the bar slides from Games to Puzzles through places in between, staying solid", async ({
    page,
  }) => {
    await open(page, WIDE, false);
    const from = (await page.locator(`header ${BAR_PIXELS}`).boundingBox())!;
    const watching = watchBar(page, `header ${BAR_PIXELS}`);

    await topLink(page, "Puzzles").click();
    const frames = await watching;

    const target = (await topLink(page, "Puzzles").boundingBox())!;
    const last = frames.at(-1)!;
    expect(last.left).toBeCloseTo(target.x + 12, 0);
    expect(last.left).toBeGreaterThan(from.x + 10);
    expect(distinct(frames, "left")).toBeGreaterThan(4);
    expect(Math.min(...frames.map((frame) => frame.opacity))).toBe(1);
  });

  test("with reduced motion the bar is at Puzzles at once, with nothing in between", async ({
    page,
  }) => {
    await open(page, WIDE, true);
    const watching = watchBar(page, `header ${BAR_PIXELS}`);

    await topLink(page, "Puzzles").click();
    const frames = await watching;

    const target = (await topLink(page, "Puzzles").boundingBox())!;
    expect(frames.at(-1)!.left).toBeCloseTo(target.x + 12, 0);
    expect(distinct(frames, "left")).toBeLessThanOrEqual(2);
    expect(Math.min(...frames.map((frame) => frame.opacity))).toBe(1);
  });
});

test.describe("the bottom bar", () => {
  test("the bar slides to the next tab, with its height unchanged even when the page was scrolled", async ({
    page,
  }) => {
    await open(page, PHONE, false);
    await page.evaluate(() =>
      scrollTo(0, document.documentElement.scrollHeight),
    );
    expect(await page.evaluate(() => scrollY)).toBeGreaterThan(0);
    const watching = watchBar(page, `${BAR} ${BAR_PIXELS}`);

    await tabLink(page, "Weak spots").click();
    const frames = await watching;

    const target = (await tabLink(page, "Weak spots").boundingBox())!;
    const last = frames.at(-1)!;
    expect(last.left).toBeCloseTo(target.x + target.width * 0.22, 0);
    expect(distinct(frames, "left")).toBeGreaterThan(4);
    expect(distinct(frames, "top")).toBe(1);
    expect(Math.min(...frames.map((frame) => frame.opacity))).toBe(1);
  });

  test("with reduced motion the bar is at the next tab at once, with nothing in between", async ({
    page,
  }) => {
    await open(page, PHONE, true);
    const watching = watchBar(page, `${BAR} ${BAR_PIXELS}`);

    await tabLink(page, "Bots").click();
    const frames = await watching;

    const target = (await tabLink(page, "Bots").boundingBox())!;
    expect(frames.at(-1)!.left).toBeCloseTo(target.x + target.width * 0.22, 0);
    expect(distinct(frames, "left")).toBeLessThanOrEqual(2);
  });

  test("the bar moves into More for a page in More, and back to a tab", async ({
    page,
  }) => {
    await open(page, PHONE, false);

    await page.locator(BAR).getByRole("button", { name: /^More/ }).click();
    await page
      .locator(BAR)
      .getByRole("link", { name: "Settings", exact: true })
      .click();

    await expect(page).toHaveURL(/\/settings$/);
    await expect(page.locator(`${BAR} ${BAR_PIXELS}`)).toHaveCount(1);
    await expect(
      page
        .locator(BAR)
        .getByRole("button", { name: /^More/ })
        .locator(BAR_PIXELS),
    ).toHaveCount(1);

    await tabLink(page, "Games").click();

    await expect(page).toHaveURL(/\/games$/);
    await expect(tabLink(page, "Games").locator(BAR_PIXELS)).toHaveCount(1);
    await expect(page.locator(`${BAR} ${BAR_PIXELS}`)).toHaveCount(1);
  });
});

test("each bar shows only on its own side of 1024 pixels", async ({ page }) => {
  await open(page, { width: LG - 1, height: 800 }, false);

  await page.setViewportSize({ width: LG, height: 800 });
  await expect(page.locator(`header ${BAR_PIXELS}`)).toBeVisible();
  await expect(page.locator(`${BAR} ${BAR_PIXELS}`)).toBeHidden();
  await page.setViewportSize({ width: LG - 1, height: 800 });
  await expect(page.locator(`${BAR} ${BAR_PIXELS}`)).toBeVisible();
});
