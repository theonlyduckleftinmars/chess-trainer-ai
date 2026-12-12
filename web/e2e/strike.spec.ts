import { expect, test, type Page } from "@playwright/test";
import { expectNoViolations, watchForViolations } from "./policy";
import {
  aBatch,
  aBlackPuzzle,
  aPuzzle,
  openPuzzles,
  showFirstPuzzle,
  solved,
} from "./puzzlesData";

const SIZES = [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const;
const MID_SEQUENCE_MS = 300;
const SEQUENCE_MS = 1000;
const MIN_WORD_CONTRAST = 4.5;
const MIN_BOLT_CONTRAST = 2;
const SWAP_SETTLED_MS = 100;

type Shift = { at: number; value: number; inStrike: boolean };
type Seen = {
  mounts: number;
  firstAt: number | null;
  mountedAt: number | null;
  shifts: Shift[];
};
type Look = {
  at: number;
  centreX: number;
  centreY: number;
  viewport: { width: number; height: number };
  barTop: number | null;
  covered: boolean;
  word: number;
  bolt: number;
};

const band = (page: Page) => page.locator("[data-strike='band']");
const sticker = (page: Page) => page.locator("[data-strike='sticker']");
const nextButton = (page: Page) =>
  page.getByRole("button", { name: "Next puzzle" });
const seen = (page: Page) =>
  page.evaluate(() => (window as unknown as { strikeSeen: Seen }).strikeSeen);

async function watchBand(page: Page) {
  await page.addInitScript(() => {
    const state: Seen = {
      mounts: 0,
      firstAt: null,
      mountedAt: null,
      shifts: [],
    };
    Object.assign(window, { strikeSeen: state });
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        const shift = entry as PerformanceEntry & {
          value: number;
          hadRecentInput: boolean;
          sources?: { node: Node | null }[];
        };
        state.shifts.push({
          at: shift.startTime,
          value: shift.value,
          inStrike: (shift.sources ?? []).some(({ node }) =>
            (node instanceof Element ? node : node?.parentElement)?.closest(
              "[data-strike]",
            ),
          ),
        });
      }
    }).observe({ type: "layout-shift", buffered: true });
    new MutationObserver(() => {
      const present = document.querySelector("[data-strike='band']") !== null;
      if (present && state.mountedAt === null) {
        state.mounts += 1;
        state.mountedAt = performance.now();
        state.firstAt ??= state.mountedAt;
      }
      if (!present) state.mountedAt = null;
    }).observe(document, { childList: true, subtree: true });
  });
}

function lookAt(page: Page, ms: number) {
  return page.evaluate(
    (after) =>
      new Promise<Look>((resolve, reject) => {
        const state = (window as unknown as { strikeSeen: Seen }).strikeSeen;
        const started = performance.now();
        const tick = () => {
          if (state.mountedAt === null) {
            if (performance.now() - started > 3000) {
              reject(new Error("The band never mounted."));
              return;
            }
            setTimeout(tick, 4);
            return;
          }
          const wait = state.mountedAt + after - performance.now();
          if (wait > 0) {
            setTimeout(tick, wait);
            return;
          }
          const node = document.querySelector("[data-strike='band']");
          if (!node) {
            reject(new Error("The band went before it was looked at."));
            return;
          }
          const box = node.getBoundingClientRect();
          const centreX = box.left + box.width / 2;
          const centreY = box.top + box.height / 2;
          const bar = document.querySelector("nav[data-tab-bar]");
          const barTop =
            bar?.checkVisibility() === true
              ? bar.getBoundingClientRect().top
              : null;
          const hit = document.elementFromPoint(centreX, centreY);

          const context = document
            .createElement("canvas")
            .getContext("2d", { willReadFrequently: true });
          if (!context) throw new Error("no canvas to resolve colours with");
          const luminance = (css: string) => {
            context.clearRect(0, 0, 1, 1);
            context.fillStyle = css;
            context.fillRect(0, 0, 1, 1);
            const [r, g, b] = context.getImageData(0, 0, 1, 1).data;
            const [lr, lg, lb] = [r, g, b].map((channel) => {
              const value = channel / 255;
              return value <= 0.04045
                ? value / 12.92
                : ((value + 0.055) / 1.055) ** 2.4;
            });
            return 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
          };
          const ratio = (a: string, b: string) => {
            const [high, low] = [luminance(a), luminance(b)].sort(
              (x, y) => y - x,
            );
            return (high + 0.05) / (low + 0.05);
          };
          const ground = getComputedStyle(node).backgroundColor;
          const ink = node.querySelector("span.relative");
          const cut = node.querySelector("svg");
          resolve({
            at: performance.now() - state.mountedAt,
            centreX,
            centreY,
            viewport: { width: innerWidth, height: innerHeight },
            barTop,
            covered: hit !== null && node.contains(hit),
            word: ink ? ratio(getComputedStyle(ink).color, ground) : 0,
            bolt: cut ? ratio(getComputedStyle(cut).fill, ground) : 0,
          });
        };
        tick();
      }),
    ms,
  );
}

async function tapSolve(page: Page) {
  const plate = await showFirstPuzzle(page);
  await plate.evaluate((node) => node.scrollIntoView({ block: "end" }));
  await page.locator("[data-tap='f3']").click();
  await page.locator("[data-tap='e5']").click();
}

async function quietSolve(page: Page, move = "d2d3") {
  await page.getByRole("combobox", { name: "Your move" }).selectOption(move);
  await page
    .getByRole("button", { name: "Play" })
    .evaluate((node) => (node as HTMLButtonElement).click());
}

for (const [width, height] of SIZES) {
  test(`the band's centre is inside the viewport, above the tab bar, about 300 ms in, with the board at the foot of the screen, at ${width} by ${height}`, async ({
    page,
  }) => {
    await watchBand(page);
    await openPuzzles(page, { width, height });
    await tapSolve(page);

    const look = await lookAt(page, MID_SEQUENCE_MS);

    const floor = look.barTop ?? look.viewport.height;
    expect(look.at).toBeGreaterThanOrEqual(MID_SEQUENCE_MS);
    expect(look.at).toBeLessThan(MID_SEQUENCE_MS + 60);
    expect(look.centreX).toBeGreaterThan(0);
    expect(look.centreX).toBeLessThan(look.viewport.width);
    expect(look.centreY).toBeGreaterThan(0);
    expect(look.centreY).toBeLessThan(floor);
    expect(look.covered).toBe(false);
    test.info().annotations.push({
      type: "band centre",
      description: `${width}x${height}: centre ${Math.round(look.centreX)}, ${Math.round(look.centreY)} at ${Math.round(look.at)} ms; bar top ${look.barTop === null ? "none" : Math.round(look.barTop)}; word ${look.word.toFixed(2)}:1; bolt ${look.bolt.toFixed(2)}:1`,
    });
    console.log(
      `${test.info().project.name} ${width}x${height}: band centre ${Math.round(look.centreX)}, ${Math.round(look.centreY)} at ${Math.round(look.at)} ms; viewport ${look.viewport.width}x${look.viewport.height}; bar top ${look.barTop === null ? "none" : Math.round(look.barTop)}; word ${look.word.toFixed(2)}:1; bolt ${look.bolt.toFixed(2)}:1`,
    );
  });

  test(`the whole sequence runs with no policy violation, no layout shift from the band or sticker or after the panel arrives, and an unchanged status line, and leaves the flat sticker, at ${width} by ${height}`, async ({
    page,
  }) => {
    const violations = await watchForViolations(page);
    await watchBand(page);
    await openPuzzles(page, { width, height });
    await showFirstPuzzle(page);

    await quietSolve(page);
    const look = await lookAt(page, MID_SEQUENCE_MS);
    await expect(band(page)).toHaveCount(0, { timeout: SEQUENCE_MS * 2 });

    expect(look.word).toBeGreaterThanOrEqual(MIN_WORD_CONTRAST);
    expect(look.bolt).toBeGreaterThanOrEqual(MIN_BOLT_CONTRAST);
    expect((await seen(page)).mounts).toBe(1);
    await expect(sticker(page)).toHaveText("SOLVED");
    await expect(sticker(page)).toHaveCSS("opacity", "1");
    await expect(
      page.getByRole("status").filter({ hasText: "Solved." }),
    ).toHaveText(/^\s*Solved\. Your winning chance stays at 62%\.\s*$/);
    await expect(
      page.getByRole("heading", { level: 3, name: "The answer" }),
    ).toBeFocused();
    await expectNoViolations(page, violations);
    const { firstAt, shifts } = await seen(page);
    expect(shifts.filter((shift) => shift.inStrike)).toEqual([]);
    expect(
      shifts.filter((shift) => shift.at > (firstAt ?? 0) + SWAP_SETTLED_MS),
    ).toEqual([]);
  });

  test(`Next works about 300 ms in and ends the band at once, at ${width} by ${height}`, async ({
    page,
  }) => {
    const violations = await watchForViolations(page);
    await watchBand(page);
    await openPuzzles(page, {
      width,
      height,
      batches: [aBatch([aPuzzle(), aBlackPuzzle()])],
    });
    await showFirstPuzzle(page);

    await quietSolve(page);
    const look = await lookAt(page, MID_SEQUENCE_MS);
    expect(look.covered).toBe(false);
    await page.keyboard.press("Tab");
    await expect(nextButton(page)).toBeFocused();
    await page.keyboard.press("Enter");

    await expect(
      page.getByRole("heading", { level: 2, name: "Puzzle 2 of 2" }),
    ).toBeFocused();
    await expect(band(page)).toHaveCount(0);
    await expect(sticker(page)).toHaveCount(0);
    await expectNoViolations(page, violations);
  });
}

test("a second solve inside a second shows the sticker and no band", async ({
  page,
}) => {
  await watchBand(page);
  await openPuzzles(page, {
    batches: [aBatch([aPuzzle(), aBlackPuzzle()])],
    attempt: { data: solved },
  });
  await showFirstPuzzle(page);

  await quietSolve(page);
  await lookAt(page, MID_SEQUENCE_MS / 2);
  await nextButton(page).evaluate((node) =>
    (node as HTMLButtonElement).click(),
  );
  await expect(
    page.getByRole("heading", { level: 2, name: "Puzzle 2 of 2" }),
  ).toBeVisible();
  await quietSolve(page, "e7e5");

  await expect(sticker(page)).toHaveText("SOLVED");
  await page.waitForTimeout(SEQUENCE_MS);
  expect((await seen(page)).mounts).toBe(1);
  await expect(band(page)).toHaveCount(0);
});

test("a solve after the hints says FOUND IT", async ({ page }) => {
  await watchBand(page);
  await openPuzzles(page);
  await showFirstPuzzle(page);
  await page.getByRole("button", { name: "Hint: what went wrong" }).click();

  await quietSolve(page);

  await expect(band(page)).toContainText("FOUND IT!");
  await expect(sticker(page)).toHaveText("FOUND IT");
});

for (const [width, height] of SIZES) {
  test(`under reduced motion the band never mounts and the sticker only fades in, at ${width} by ${height}`, async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const violations = await watchForViolations(page);
    await watchBand(page);
    await openPuzzles(page, { width, height });
    await showFirstPuzzle(page);

    await quietSolve(page);

    await expect(sticker(page)).toHaveText("SOLVED");
    await expect(sticker(page)).toHaveCSS("opacity", "1");
    await page.waitForTimeout(SEQUENCE_MS + 300);
    expect((await seen(page)).mounts).toBe(0);
    await expect(band(page)).toHaveCount(0);
    await expectNoViolations(page, violations);
  });
}
