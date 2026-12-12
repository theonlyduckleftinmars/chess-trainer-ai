import type { Page } from "@playwright/test";
import { showFirstPuzzle } from "./puzzlesData";

export const MID_SEQUENCE_MS = 300;
export const LATE_SEQUENCE_MS = 800;
export const SEQUENCE_MS = 1000;
const SCROLL_STEADY_MS = 120;
const SCROLL_STEADY_TICKS = 3;

type Shift = { at: number; value: number; inStrike: boolean };
export type Seen = {
  mounts: number;
  firstAt: number | null;
  mountedAt: number | null;
  shifts: Shift[];
  focused: string[];
};
export type Look = {
  at: number;
  centreX: number;
  centreY: number;
  viewport: { width: number; height: number };
  barTop: number | null;
  covered: boolean;
  fits: boolean;
  plateShown: boolean;
  word: number;
  plate: number;
  edge: number;
};

export const band = (page: Page) => page.locator("[data-strike='band']");
export const sticker = (page: Page) => page.locator("[data-strike='sticker']");
export const nextButton = (page: Page) =>
  page.getByRole("button", { name: "Next puzzle" });
export const seen = (page: Page) =>
  page.evaluate(() => (window as unknown as { strikeSeen: Seen }).strikeSeen);

export async function watchBand(page: Page) {
  await page.addInitScript(() => {
    const state: Seen = {
      mounts: 0,
      firstAt: null,
      mountedAt: null,
      shifts: [],
      focused: [],
    };
    Object.assign(window, { strikeSeen: state });
    document.addEventListener(
      "focusin",
      (event) => {
        if (event.target instanceof Element)
          state.focused.push(event.target.id);
      },
      true,
    );
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        const shift = entry as PerformanceEntry & {
          value: number;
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

export function lookAt(page: Page, ms: number) {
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
          const panel = node?.querySelector("[data-strike='panel']");
          const bolt = node?.querySelector("[data-strike='bolt']");
          const word = node?.querySelector("[data-strike='word']");
          const plate = node?.querySelector("[data-strike='plate']");
          const frame = document.querySelector(".board-plate");
          if (!node || !panel || !bolt || !word || !plate || !frame) {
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
          const inside = (element: Element) => {
            const rect = element.getBoundingClientRect();
            const around = frame.getBoundingClientRect();
            return (
              rect.left >= around.left &&
              rect.right <= around.right &&
              rect.top >= around.top &&
              rect.bottom <= around.bottom
            );
          };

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
          const ground = getComputedStyle(panel).backgroundColor;
          const moved = new DOMMatrix(getComputedStyle(plate).transform);
          resolve({
            at: performance.now() - state.mountedAt,
            centreX,
            centreY,
            viewport: { width: innerWidth, height: innerHeight },
            barTop,
            covered: hit !== null && node.contains(hit),
            fits: inside(panel) && inside(bolt),
            plateShown: moved.m41 > 0 && moved.m42 > 0,
            word: ratio(getComputedStyle(word).color, ground),
            plate: ratio(getComputedStyle(plate).color, ground),
            edge: ratio(ground, getComputedStyle(node).backgroundColor),
          });
        };
        tick();
      }),
    ms,
  );
}

export async function tapSolve(page: Page, hints = 0) {
  const plate = await showFirstPuzzle(page);
  for (let used = 0; used < hints; used += 1) {
    await page.getByRole("button", { name: /^Hint:/ }).click();
  }
  await plate.evaluate((node) => node.scrollIntoView({ block: "end" }));
  await page.locator("[data-tap='f3']").click();
  await page.locator("[data-tap='e5']").click();
}

export async function quietSolve(page: Page, move = "d2d3") {
  await page.getByRole("combobox", { name: "Your move" }).selectOption(move);
  await page
    .getByRole("button", { name: "Play" })
    .evaluate((node) => (node as HTMLButtonElement).click());
}

export async function scrollSettled(page: Page) {
  let last = Number.NaN;
  let steady = 0;
  while (steady < SCROLL_STEADY_TICKS) {
    const now = await page.evaluate(() => scrollY);
    steady = now === last ? steady + 1 : 0;
    last = now;
    await page.waitForTimeout(SCROLL_STEADY_MS);
  }
  return last;
}

export function roomOf(page: Page, selector: string) {
  return page.evaluate((target) => {
    const element =
      target === ":focus"
        ? document.activeElement
        : document.querySelector(target);
    const bar = document.querySelector("nav[data-tab-bar]");
    const floor =
      bar?.checkVisibility() === true
        ? bar.getBoundingClientRect().top
        : innerHeight;
    const rect = element?.getBoundingClientRect();
    return rect ? { top: rect.top, bottom: rect.bottom, floor } : null;
  }, selector);
}
