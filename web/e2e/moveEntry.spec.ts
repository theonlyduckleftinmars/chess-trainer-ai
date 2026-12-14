import { expect, test, type Locator, type Page } from "@playwright/test";
import {
  aBatch,
  aPuzzle,
  attemptBodies,
  FACING_PAWNS,
  openPuzzles,
  PROMOTING_CAPTURES,
  showFirstPuzzle,
  START,
  wrong,
} from "./puzzlesData";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { ALL_EDGES, expectFocusRing } from "./ringProbe";
import { contrast, nearly, readSpots, type Rgb, type Spot } from "./spotPixels";

const TARGET = 44;
const MIN_SQUARE = 32;
const MIN_CONTRAST = 3;
const PHONE = 320;
const DESKTOP = 1280;
const EDGE = 2;
const RING = 0.075;

const BLACK_TO_MOVE =
  "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1";

type Scene = {
  fen?: string;
  orientation?: "white" | "black";
  hint?: string;
};

async function open(page: Page, scene: Scene = {}, width = DESKTOP) {
  const puzzle = aPuzzle({
    fen: scene.fen ?? START,
    your_color: scene.orientation ?? "white",
    hint_square: scene.hint ?? "e2",
    previous_move: null,
    previous_san: null,
  });
  const { calls } = await openPuzzles(page, {
    batches: [aBatch([puzzle])],
    attempt: { data: wrong },
    width,
  });
  const plate = await showFirstPuzzle(page);
  return { plate, calls };
}

const sent = (calls: Parameters<typeof attemptBodies>[0]) =>
  attemptBodies(calls).map((body) => body.move);
const yourMove = (page: Page) =>
  page.getByRole("combobox", { name: "Your move" });
const playButton = (page: Page) => page.getByRole("button", { name: "Play" });

async function expectFocusOn(page: Page, target: Locator) {
  await expect(target).toBeFocused();
  expect(
    await page.evaluate(() => document.activeElement === document.body),
  ).toBe(false);
}

async function clickSquare(page: Page, square: string) {
  const box = await page.locator(`[data-square="${square}"]`).boundingBox();
  if (!box) throw new Error(`no square ${square}`);
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
}

test("the page keeps to the Content Security Policy, and its text reads at AA", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const { response } = await openPuzzles(page, {
    batches: [aBatch([aPuzzle()])],
    attempt: { data: wrong },
  });
  await showFirstPuzzle(page);

  expect(response?.headers()["content-security-policy"]).toContain(
    "default-src 'self'",
  );
  await yourMove(page).focus();
  await page.keyboard.type("Knight f3 takes e5");
  await playButton(page).click();
  await expect(page.getByText(/^Not quite\./)).toBeVisible();
  await expectReadable(page.locator("main"));
  await playButton(page).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expectReadable(page.locator("main"));
  await expectNoViolations(page, violations);
});

for (const width of [PHONE, DESKTOP]) {
  test(`the select and Play are at least 44 pixels tall, at ${width} pixels`, async ({
    page,
  }) => {
    await open(page, {}, width);

    for (const control of [yourMove(page), playButton(page)]) {
      const box = await control.boundingBox();
      expect(box?.height).toBeGreaterThanOrEqual(TARGET);
      expect(box?.width).toBeGreaterThanOrEqual(TARGET);
    }
  });

  test(`the select and Play show a ring on all four sides when keyboard-focused, at ${width} pixels`, async ({
    page,
  }) => {
    await open(page, {}, width);

    await expectFocusRing(page, yourMove(page), ALL_EDGES);
    await expectFocusRing(page, playButton(page), ALL_EDGES);
  });
}

test("the squares are at least 32 pixels wide and nothing scrolls sideways at 320 pixels, with the longest option chosen", async ({
  page,
}) => {
  await open(page, { fen: PROMOTING_CAPTURES }, PHONE);
  const options = await yourMove(page).locator("option").all();
  const labels = await Promise.all(options.map((o) => o.textContent()));
  const longest = labels.reduce((a, b) =>
    (b ?? "").length > (a ?? "").length ? b : a,
  );
  await yourMove(page).selectOption({ label: longest ?? "" });

  const widths = await page.$$eval("[data-square]", (squares) =>
    squares.map((square) => square.getBoundingClientRect().width),
  );
  expect(widths).toHaveLength(64);
  expect(Math.min(...widths)).toBeGreaterThanOrEqual(MIN_SQUARE);
  const { scroll, view } = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    view: document.documentElement.clientWidth,
  }));
  expect(scroll).toBeLessThanOrEqual(view);
});

test("a move is made with the keyboard alone, and focus is never left on the page", async ({
  page,
}) => {
  const { calls } = await open(page);
  await page.getByText(/^Filters:/).click();

  const stops = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>("main *")]
      .filter((element) => element.tabIndex >= 0 && !element.closest("[inert]"))
      .map((element) => element.localName),
  );
  expect(stops.slice(0, 7)).toEqual([
    "a",
    "a",
    "summary",
    "select",
    "select",
    "select",
    "button",
  ]);
  expect(stops).not.toContain("div");

  await yourMove(page).focus();
  await expectFocusOn(page, yourMove(page));
  await page.keyboard.type("Knight g1 to f3");
  await expect(yourMove(page)).toHaveValue("g1f3");
  await page.keyboard.press("Tab");
  await expectFocusOn(page, playButton(page));
  await page.keyboard.press("Enter");

  await expect.poll(() => sent(calls)).toEqual(["g1f3"]);
  await expectFocusOn(page, yourMove(page));
  await expect(yourMove(page)).toHaveValue("");

  await page.keyboard.press("Tab");
  await expectFocusOn(page, playButton(page));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toHaveText("Choose a move first.");
  await expectFocusOn(page, yourMove(page));
  expect(sent(calls)).toEqual(["g1f3"]);
});

test("a mouse click on a piece, then on a target, makes the move, on the board as it is painted", async ({
  page,
}) => {
  const { calls } = await open(page);

  await clickSquare(page, "e2");
  await clickSquare(page, "e2");
  await clickSquare(page, "e7");
  await expect(page.getByText(/^Not quite\./)).toHaveCount(0);
  expect(sent(calls)).toEqual([]);
  await clickSquare(page, "e2");
  await clickSquare(page, "e4");

  await expect.poll(() => sent(calls)).toEqual(["e2e4"]);
});

test("a click lands on the right square when the board is turned around", async ({
  page,
}) => {
  const { calls } = await open(page, {
    fen: BLACK_TO_MOVE,
    orientation: "black",
  });

  await clickSquare(page, "e7");
  await clickSquare(page, "e5");

  await expect.poll(() => sent(calls)).toEqual(["e7e5"]);
});

test.describe("on a touch screen", () => {
  test.use({ hasTouch: true });

  test("a tap on a piece, then on a target, makes the move", async ({
    page,
  }) => {
    const { calls, plate } = await open(page, {}, PHONE);
    await plate.scrollIntoViewIfNeeded();
    const centre = async (square: string) => {
      const box = await page.locator(`[data-square="${square}"]`).boundingBox();
      if (!box) throw new Error(`no square ${square}`);
      return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
    };

    const from = await centre("g1");
    await page.touchscreen.tap(from.x, from.y);
    const to = await centre("f3");
    await page.touchscreen.tap(to.x, to.y);

    await expect.poll(() => sent(calls)).toEqual(["g1f3"]);
  });
});

const shade = (square: string): "light" | "dark" =>
  (square.charCodeAt(0) - 97 + Number(square[1])) % 2 === 1 ? "dark" : "light";

const corner = (square: string, right: boolean, bottom: boolean): Spot => ({
  square,
  fx: right ? 1 : 0,
  fy: bottom ? 1 : 0,
  px: right ? -EDGE : EDGE,
  py: bottom ? -EDGE : EDGE,
});
const corners = (square: string) =>
  [false, true].flatMap((right) =>
    [false, true].map((bottom) => corner(square, right, bottom)),
  );
const middles = (square: string): Spot[] => [
  { square, fx: 0.5, fy: 0, py: EDGE },
  { square, fx: 0.5, fy: 1, py: -EDGE },
  { square, fx: 0, fy: 0.5, px: EDGE },
  { square, fx: 1, fy: 0.5, px: -EDGE },
];
const ringPoints = (square: string): Spot[] => [
  { square, fx: 0.5, fy: RING },
  { square, fx: 0.5, fy: 1 - RING },
  { square, fx: RING, fy: 0.5 },
  { square, fx: 1 - RING, fy: 0.5 },
];

type Shape = { name: string; square: string; on: Spot[]; off: Spot[] };

const bracket = (square: string): Shape => ({
  name: "selected piece: corner brackets",
  square,
  on: corners(square),
  off: middles(square),
});
const dot = (square: string): Shape => ({
  name: "target: dot",
  square,
  on: [{ square, fx: 0.5, fy: 0.5 }],
  off: [...corners(square), ...middles(square)],
});
const ring = (square: string): Shape => ({
  name: "capture: ring",
  square,
  on: ringPoints(square),
  off: corners(square),
});
const flag = (square: string): Shape => ({
  name: "hint: corner flag",
  square,
  on: [corner(square, true, false)],
  off: [
    corner(square, false, false),
    corner(square, false, true),
    corner(square, true, true),
    { square, fx: 0.5, fy: 0.5 },
    ...middles(square),
  ],
});

const scenes: {
  name: string;
  scene: Scene;
  taps: string[];
  hints: boolean;
  shapes: Shape[];
}[] = [
  {
    name: "a pawn on a light square",
    scene: {},
    taps: ["e2"],
    hints: false,
    shapes: [bracket("e2"), dot("e3"), dot("e4")],
  },
  {
    name: "a pawn on a dark square",
    scene: {},
    taps: ["d2"],
    hints: false,
    shapes: [bracket("d2"), dot("d3"), dot("d4")],
  },
  {
    name: "a capture on a dark square",
    scene: { fen: FACING_PAWNS },
    taps: ["d4"],
    hints: false,
    shapes: [bracket("d4"), ring("e5")],
  },
  {
    name: "a capture on a light square",
    scene: { fen: FACING_PAWNS },
    taps: ["e4"],
    hints: false,
    shapes: [bracket("e4"), ring("d5")],
  },
  {
    name: "a hint on a dark square",
    scene: { hint: "e5" },
    taps: [],
    hints: true,
    shapes: [flag("e5")],
  },
  {
    name: "a hint on a light square",
    scene: { hint: "d5" },
    taps: [],
    hints: true,
    shapes: [flag("d5")],
  },
];

for (const { name, scene, taps, hints, shapes } of scenes) {
  test(`the marks differ by shape and reach 3:1 on their squares, for ${name}`, async ({
    page,
  }) => {
    const { plate } = await open(page, scene);
    if (hints) {
      await page.getByRole("button", { name: "Hint: what went wrong" }).click();
      await page.getByRole("button", { name: "Hint: which piece" }).click();
      await expect(page.getByText(/^Hint 2:/)).toBeVisible();
    }
    for (const square of taps) await clickSquare(page, square);

    for (const shape of shapes) {
      const { pixels, tokens } = await readSpots(plate, [
        ...shape.on,
        ...shape.off,
      ]);
      const bare = tokens[shade(shape.square)];
      const on: Rgb[] = pixels.slice(0, shape.on.length);
      const off: Rgb[] = pixels.slice(shape.on.length);

      expect(
        contrast(tokens.mark, tokens.light),
        `${shape.name}, token on light`,
      ).toBeGreaterThanOrEqual(MIN_CONTRAST);
      expect(
        contrast(tokens.mark, tokens.dark),
        `${shape.name}, token on dark`,
      ).toBeGreaterThanOrEqual(MIN_CONTRAST);
      for (const pixel of on) {
        expect(nearly(pixel, tokens.mark), `${shape.name} drawn`).toBe(true);
        expect(contrast(pixel, bare), shape.name).toBeGreaterThanOrEqual(
          MIN_CONTRAST,
        );
      }
      for (const pixel of off) {
        expect(nearly(pixel, bare), `${shape.name} stays off the rest`).toBe(
          true,
        );
      }
    }
  });
}

test("a click on a square that is no target clears the marks", async ({
  page,
}) => {
  const { plate } = await open(page);
  const corner = { square: "e2", fx: 0, fy: 0, px: EDGE, py: EDGE };

  await clickSquare(page, "e2");
  const picked = await readSpots(plate, [corner]);
  expect(nearly(picked.pixels[0], picked.tokens.mark)).toBe(true);

  await clickSquare(page, "e5");
  const cleared = await readSpots(plate, [corner]);
  expect(nearly(cleared.pixels[0], cleared.tokens.light)).toBe(true);
});
