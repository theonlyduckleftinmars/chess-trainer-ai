import { expect, test, type Locator, type Page } from "@playwright/test";
import { expectLittleShift } from "./layoutShift";
import { expectNoViolations, watchForViolations } from "./policy";
import {
  aBatch,
  aPuzzle,
  attemptBodies,
  openPuzzles,
  PROMOTING_CAPTURES,
  showFirstPuzzle,
  solved,
  START,
  wrong,
} from "./puzzlesData";
import { nearly, readSpots } from "./spotPixels";

const BLACK_TO_MOVE =
  "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1";
const PHONE = 320;
const DESKTOP = 1280;
const STEPS = 8;
const SLOW_ANSWER_MS = 600;
const SWIPE_PX = 160;
const SCROLLED_PX = 40;

type Scene = { fen?: string; orientation?: "white" | "black" };

async function open(
  page: Page,
  scene: Scene = {},
  width = DESKTOP,
  extra: Parameters<typeof openPuzzles>[1] = {},
) {
  const puzzle = aPuzzle({
    fen: scene.fen ?? START,
    your_color: scene.orientation ?? "white",
    hint_square: "e2",
    previous_move: null,
    previous_san: null,
  });
  const { calls } = await openPuzzles(page, {
    batches: [aBatch([puzzle])],
    attempt: { data: wrong },
    width,
    list: false,
    ...extra,
  });
  const plate = await showFirstPuzzle(page);
  return { plate, calls };
}

const sent = (calls: Parameters<typeof attemptBodies>[0]) =>
  attemptBodies(calls).map((body) => body.move);

async function centre(page: Page, square: string) {
  const box = await page.locator(`[data-square="${square}"]`).boundingBox();
  if (!box) throw new Error(`no square ${square}`);
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

async function lift(page: Page, from: string, to: string) {
  const start = await centre(page, from);
  const end = await centre(page, to);
  await page.mouse.move(start.x, start.y);
  await page.mouse.down();
  await page.mouse.move(end.x, end.y, { steps: STEPS });
  return end;
}

async function drag(page: Page, from: string, to: string) {
  await lift(page, from, to);
  await page.mouse.up();
}

const frames = (page: Page) =>
  page.evaluate(
    () =>
      new Promise<void>((done) =>
        requestAnimationFrame(() => requestAnimationFrame(() => done())),
      ),
  );
const piece = (page: Page, square: string) =>
  page.locator(`[data-square="${square}"] [data-piece]`);
const copy = (plate: Locator) => plate.locator("[data-tap] ~ div svg");
async function marked(plate: Locator, square: string) {
  const { pixels, tokens } = await readSpots(plate, [
    { square, fx: 0.5, fy: 0.5 },
  ]);
  return nearly(pixels[0], tokens.mark);
}

async function expectPutBack(
  page: Page,
  plate: Locator,
  calls: Parameters<typeof sent>[0],
) {
  await frames(page);
  await expect(piece(page, "e2")).toHaveAttribute("data-piece", "wP");
  expect(await marked(plate, "e3")).toBe(false);
  await expect(copy(plate)).toHaveCount(0);
  expect(sent(calls)).toEqual([]);
  await drag(page, "e2", "e4");
  await expect.poll(() => sent(calls)).toEqual(["e2e4"]);
}

test("a piece dragged to a legal square sends that move once", async ({
  page,
}) => {
  const { calls } = await open(page);

  await drag(page, "e2", "e4");
  await page.waitForTimeout(300);

  expect(sent(calls)).toEqual(["e2e4"]);
});

test("the lifted piece leaves its square within two frames, its targets are marked and its copy follows the pointer", async ({
  page,
}) => {
  const { plate } = await open(page);

  const end = await lift(page, "e2", "e4");
  await frames(page);

  await expect(piece(page, "e2")).toHaveCount(0);
  const held = await copy(plate).boundingBox();
  expect(held && held.x + held.width / 2).toBeCloseTo(end.x, 0);
  expect(held && held.y + held.height / 2).toBeCloseTo(end.y, 0);
  await expect(
    copy(plate).locator("xpath=ancestor::*[@aria-hidden]"),
  ).not.toHaveCount(0);
  expect(
    await copy(plate).evaluate(
      (node) => getComputedStyle(node.parentElement!).pointerEvents,
    ),
  ).toBe("none");
  expect(await marked(plate, "e3")).toBe(true);
  expect(await marked(plate, "e5")).toBe(false);
  await page.mouse.up();
});

for (const [name, drop] of [
  ["an illegal square", async (page: Page) => lift(page, "e2", "e5")],
  [
    "outside the board",
    async (page: Page) => {
      await lift(page, "e2", "e4");
      await page.mouse.move(5, 5, { steps: STEPS });
    },
  ],
] as const) {
  test(`a drop on ${name} puts the piece back and sends nothing`, async ({
    page,
  }) => {
    const { plate, calls } = await open(page);

    await drop(page);
    await page.mouse.up();

    await expectPutBack(page, plate, calls);
  });
}

test("Escape puts the piece back, and letting go afterwards sends nothing", async ({
  page,
}) => {
  const { plate, calls } = await open(page);

  await lift(page, "e2", "e4");
  await page.keyboard.press("Escape");
  await page.mouse.up();

  await expectPutBack(page, plate, calls);
});

test("dragging the opponent's piece or an empty square moves nothing", async ({
  page,
}) => {
  const { plate, calls } = await open(page);

  await lift(page, "e7", "e5");
  await frames(page);
  await expect(piece(page, "e7")).toHaveAttribute("data-piece", "bP");
  await page.mouse.up();
  await lift(page, "e4", "e5");
  await page.mouse.up();

  await expectPutBack(page, plate, calls);
});

test("a drag works on a board turned around", async ({ page }) => {
  const { calls } = await open(page, {
    fen: BLACK_TO_MOVE,
    orientation: "black",
  });

  await drag(page, "e7", "e5");

  await expect.poll(() => sent(calls)).toEqual(["e7e5"]);
});

test("a pawn dragged onto the last rank is sent as a queen", async ({
  page,
}) => {
  const { calls } = await open(page, { fen: PROMOTING_CAPTURES });

  await drag(page, "a7", "a8");

  await expect.poll(() => sent(calls)).toEqual(["a7a8q"]);
});

test("the click after a drop sends nothing more", async ({ page }) => {
  const { calls } = await open(page);

  await drag(page, "g1", "f3");
  await expect.poll(() => sent(calls)).toEqual(["g1f3"]);
  await page.waitForTimeout(300);
  expect(sent(calls)).toEqual(["g1f3"]);
});

test("the copy held at the right edge widens nothing, at 320 pixels", async ({
  page,
}) => {
  const { plate } = await open(page, {}, PHONE);
  const start = await centre(page, "h2");

  await page.mouse.move(start.x, start.y);
  await page.mouse.down();
  await page.mouse.move(PHONE - 1, start.y, { steps: STEPS });
  await frames(page);

  const edge = await plate.boundingBox();
  const held = await copy(plate).boundingBox();
  expect(edge).not.toBeNull();
  expect(held).not.toBeNull();
  expect(held!.x + held!.width).toBeLessThanOrEqual(
    edge!.x + edge!.width + 0.5,
  );
  const { scroll, view, left } = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    view: document.documentElement.clientWidth,
    left: window.scrollX,
  }));
  expect(scroll).toBeLessThanOrEqual(view);
  expect(left).toBe(0);
  await page.mouse.up();
});

test("no text is selected after a drag off the board", async ({ page }) => {
  const { calls } = await open(page);
  const target = await page.getByRole("heading", { level: 1 }).boundingBox();
  if (!target) throw new Error("no heading");
  const start = await centre(page, "e2");

  await page.mouse.move(start.x, start.y);
  await page.mouse.down();
  await page.mouse.move(target.x + target.width, target.y, { steps: 12 });
  await page.mouse.move(target.x, target.y + target.height, { steps: 12 });
  await page.mouse.up();

  expect(await page.evaluate(() => window.getSelection()?.toString())).toBe("");
  expect(sent(calls)).toEqual([]);
});

for (const reducedMotion of ["no-preference", "reduce"] as const) {
  test(`a piece put back is at its square at once, with ${reducedMotion === "reduce" ? "reduced" : "full"} motion`, async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion });
    await open(page);

    await lift(page, "e2", "e5");
    await frames(page);
    await expect(piece(page, "e2")).toHaveCount(0);
    await page.mouse.up();
    await frames(page);

    const [at, home] = await Promise.all([
      piece(page, "e2").boundingBox(),
      page.locator('[data-square="e2"]').boundingBox(),
    ]);
    expect(at).toEqual(home);
    expect(
      await piece(page, "e2").evaluate(
        (node) => getComputedStyle(node).transform,
      ),
    ).toBe("none");
  });
}

test("the piece stays on its target while the check is pending, a line says so, and it goes back on a wrong try", async ({
  page,
}) => {
  await open(page, {}, DESKTOP, { delayMs: SLOW_ANSWER_MS });

  await drag(page, "e2", "e4");
  await frames(page);

  await expect(piece(page, "e4")).toHaveAttribute("data-piece", "wP");
  await expect(piece(page, "e2")).toHaveCount(0);
  await expect(page.getByText("Checking your move...")).toBeVisible();
  await expect(page.getByText(/^Not quite\./)).toBeVisible();
  await expect(piece(page, "e2")).toHaveAttribute("data-piece", "wP");
  await expect(piece(page, "e4")).toHaveCount(0);
  await expect(page.getByText("Checking your move...")).toHaveCount(0);
});

test("the piece goes back when the check fails", async ({ page }) => {
  await open(page, {}, DESKTOP, {
    delayMs: SLOW_ANSWER_MS,
    attempt: {
      status: 429,
      data: null,
      error: "daily_puzzle_check_limit",
      headers: { "retry-after": "3600" },
    },
  });

  await drag(page, "e2", "e4");
  await expect(piece(page, "e4")).toHaveAttribute("data-piece", "wP");

  await expect(page.getByRole("alert")).toBeVisible();
  await expect(piece(page, "e2")).toHaveAttribute("data-piece", "wP");
  await expect(piece(page, "e4")).toHaveCount(0);
});

for (const width of [PHONE, 375, DESKTOP]) {
  test(`dragging and dropping moves the page by 0.1 at most, at ${width} pixels`, async ({
    page,
  }) => {
    await open(page, {}, width, { delayMs: SLOW_ANSWER_MS });
    const since = await page.evaluate(() => performance.now());

    await lift(page, "e2", "e4");
    await page.mouse.up();
    await expect(page.getByText(/^Not quite\./)).toBeVisible();

    await expectLittleShift(page, since);
  });
}

test("a drag keeps to the Content Security Policy", async ({ page }) => {
  const violations = await watchForViolations(page);
  await open(page);

  await drag(page, "e2", "e4");
  await expect(page.getByText(/^Not quite\./)).toBeVisible();

  await expectNoViolations(page, violations);
});

test("a drag mid-way shows nothing of the answer, in the board or its label", async ({
  page,
}) => {
  const { plate } = await open(page, {}, DESKTOP, {
    attempt: { data: solved },
  });
  const label = await plate.getAttribute("aria-label");

  await lift(page, "e2", "e4");
  await expect(copy(plate)).toHaveCount(1);

  const layer = plate.locator("[data-tap]").first().locator("..");
  expect(await layer.evaluate((node) => node.textContent)).toBe("");
  expect(await plate.getAttribute("aria-label")).toBe(label);
  expect(await plate.innerText()).not.toMatch(/Nxe5|better|answer/i);
  await page.mouse.up();
});

test.describe("on a touch screen", () => {
  test.use({ hasTouch: true });

  type Point = { x: number; y: number };

  async function touchPath(page: Page, path: Point[]) {
    const cdp = await page.context().newCDPSession(page);
    const [first, ...rest] = path;
    await cdp.send("Input.dispatchTouchEvent", {
      type: "touchStart",
      touchPoints: [first],
    });
    for (const point of rest) {
      await cdp.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [point],
      });
      await page.waitForTimeout(16);
    }
    await cdp.send("Input.dispatchTouchEvent", {
      type: "touchEnd",
      touchPoints: [],
    });
  }

  const line = (from: Point, to: Point) =>
    Array.from({ length: STEPS + 1 }, (_, step) => ({
      x: from.x + ((to.x - from.x) * step) / STEPS,
      y: from.y + ((to.y - from.y) * step) / STEPS,
    }));

  test("a finger drags a piece to a square and the move is sent", async ({
    page,
  }) => {
    const { plate, calls } = await open(page, {}, 375);
    await plate.evaluate((node) => node.scrollIntoView({ block: "center" }));

    await touchPath(
      page,
      line(await centre(page, "g1"), await centre(page, "f3")),
    );

    await expect.poll(() => sent(calls)).toEqual(["g1f3"]);
    await page.waitForTimeout(300);
    expect(sent(calls)).toEqual(["g1f3"]);
  });

  test("a finger dropped off the board puts the piece back and sends nothing", async ({
    page,
  }) => {
    const { plate, calls } = await open(page, {}, 375);
    await plate.evaluate((node) => node.scrollIntoView({ block: "center" }));
    const start = await centre(page, "g1");

    await touchPath(page, line(start, { x: start.x, y: start.y + 80 }));
    await frames(page);

    await expect(piece(page, "g1")).toHaveAttribute("data-piece", "wN");
    expect(sent(calls)).toEqual([]);
    await touchPath(
      page,
      line(await centre(page, "g1"), await centre(page, "f3")),
    );
    await expect.poll(() => sent(calls)).toEqual(["g1f3"]);
  });

  for (const [width, height] of [
    [PHONE, 568],
    [375, 667],
  ] as const) {
    test(`a swipe from an empty square scrolls the page and one from your piece does not, at ${width} by ${height}`, async ({
      page,
    }) => {
      const { plate, calls } = await open(page, {}, width, { height });
      await plate.evaluate((node) => node.scrollIntoView({ block: "center" }));
      const empty = await centre(page, "e4");
      const own = await centre(page, "e2");
      const up = (from: Point) =>
        line(from, { x: from.x, y: from.y - SWIPE_PX });
      const scrolled = () => page.evaluate(() => window.scrollY);

      const before = await scrolled();
      await touchPath(page, up(own));
      await page.waitForTimeout(300);
      expect(await scrolled()).toBe(before);
      expect(sent(calls)).toEqual([]);

      await touchPath(page, up(empty));
      await expect.poll(scrolled).toBeGreaterThan(before + SCROLLED_PX);
    });
  }

  test("only the cells of your own pieces refuse the browser's panning", async ({
    page,
  }) => {
    await open(page);

    const actions = await page.evaluate(() =>
      Object.fromEntries(
        ["e2", "a1", "e4", "e7", "h8"].map((square) => [
          square,
          getComputedStyle(document.querySelector(`[data-tap="${square}"]`)!)
            .touchAction,
        ]),
      ),
    );

    expect(actions).toEqual({
      e2: "none",
      a1: "none",
      e4: "manipulation",
      e7: "manipulation",
      h8: "manipulation",
    });
  });
});
