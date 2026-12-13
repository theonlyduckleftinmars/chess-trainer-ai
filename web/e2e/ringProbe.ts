import { expect, type Locator, type Page } from "@playwright/test";

const MIN_CONTRAST = 3;
const MIN_WIDTH = 2;
const NEIGHBOURS = 2;
const REACH = 14;
const DEPTH = 6;
export const ALL_EDGES = ["left", "right", "top", "bottom"] as const;

type Pixel = [number, number, number];
type Edge = (typeof ALL_EDGES)[number];
type Box = { x: number; y: number; width: number; height: number };

async function readStrip(page: Page, clip: Parameters<Page["screenshot"]>[0]) {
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
            canvas.height = image.height;
            const context = canvas.getContext("2d");
            if (!context) return reject(new Error("no canvas"));
            context.drawImage(image, 0, 0);
            resolve(
              Array.from(
                context.getImageData(0, 0, image.width, image.height).data,
              ),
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

function stripAt(
  edge: Edge,
  box: Box,
  view: { width: number; height: number },
) {
  const left = Math.floor(box.x);
  const top = Math.floor(box.y);
  const right = Math.floor(box.x + box.width);
  const bottom = Math.floor(box.y + box.height);
  const midX = Math.floor(box.x + box.width / 2);
  const midY = Math.floor(box.y + box.height / 2);
  const wanted = {
    left: { x: left - REACH, y: midY, width: REACH + DEPTH, height: 1 },
    right: { x: right - DEPTH, y: midY, width: DEPTH + REACH, height: 1 },
    top: { x: midX, y: top - REACH, width: 1, height: REACH + DEPTH },
    bottom: { x: midX, y: bottom - DEPTH, width: 1, height: DEPTH + REACH },
  }[edge];
  const x = Math.max(0, wanted.x);
  const y = Math.max(0, wanted.y);
  return {
    clip: {
      x,
      y,
      width: Math.min(wanted.x + wanted.width, view.width) - x,
      height: Math.min(wanted.y + wanted.height, view.height) - y,
    },
    outwardLast: edge === "right" || edge === "bottom",
  };
}

async function readEdge(page: Page, strip: ReturnType<typeof stripAt>) {
  const { clip, outwardLast } = strip;
  if (clip.width <= 0 || clip.height <= 0) return [];
  const pixels = await readStrip(page, { clip });
  return outwardLast ? pixels.reverse() : pixels;
}

function expectRing(edge: Edge, before: Pixel[], after: Pixel[]) {
  const changed = after.flatMap((pixel, i) =>
    differs(pixel, before[i]) ? [i] : [],
  );
  expect(changed.length, `${edge} edge shows the ring`).toBeGreaterThanOrEqual(
    MIN_WIDTH,
  );
  const outer = changed[0];
  const inner = changed[changed.length - 1];
  const indicator = after[Math.floor((outer + inner) / 2)];
  const outside = after.slice(Math.max(0, outer - NEIGHBOURS), outer);
  const inside = after.slice(inner + 1, inner + 1 + NEIGHBOURS);

  expect(
    bestAgainst(indicator, outside),
    `${edge} edge, ring against what lies outside it`,
  ).toBeGreaterThanOrEqual(MIN_CONTRAST);
  expect(
    bestAgainst(indicator, inside),
    `${edge} edge, ring against what lies inside it`,
  ).toBeGreaterThanOrEqual(MIN_CONTRAST);
}

export async function expectFocusRing(
  page: Page,
  target: Locator,
  edges: readonly Edge[] = ["left"],
  frame: Locator = target,
  { revealedOnFocus = false, dismissTooltip = false } = {},
) {
  await page.evaluate(() => (document.activeElement as HTMLElement).blur());
  await frame.evaluate((element) =>
    element.scrollIntoView({ block: "center" }),
  );
  if (revealedOnFocus) await target.focus();
  const box = await frame.boundingBox();
  if (revealedOnFocus) {
    await page.evaluate(() => (document.activeElement as HTMLElement).blur());
  }
  const view = page.viewportSize();
  if (!box || !view) throw new Error("the button has no size");
  const strips = edges.map((edge) => ({ edge, ...stripAt(edge, box, view) }));
  const before = [];
  for (const strip of strips) before.push(await readEdge(page, strip));

  await target.focus();
  await page.keyboard.press("Shift");
  if (dismissTooltip) await page.keyboard.press("Escape");
  expect(await target.evaluate((el) => el.matches(":focus-visible"))).toBe(
    true,
  );
  for (const [i, strip] of strips.entries()) {
    expectRing(strip.edge, before[i], await readEdge(page, strip));
  }
}
