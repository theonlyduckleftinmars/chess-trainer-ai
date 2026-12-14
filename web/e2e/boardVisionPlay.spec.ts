import { expect, test, type Locator, type Page } from "@playwright/test";
import lines from "../src/boardVision/play/lines.json" with { type: "json" };
import { answerBoardVision, unlocking } from "./boardVisionProgress";
import { answerApi } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { aBatch } from "./puzzlesData";
import { expectReadable } from "./readable";
import { answerAuth, seed, signInAs } from "./signedIn";
import { barTop } from "./tabBarPages";

const TARGET = 44;
const FILES = "abcdefgh";
const SQUARE = /\b[a-h][1-8]\b/;
const PLAY = "/board-vision/session/play";

type Side = "white" | "black";

async function open(page: Page, width = 1280, height = 900, roll = 0) {
  await page.setViewportSize({ width, height });
  await page.addInitScript((value) => {
    Math.random = () => value;
    const slides: number[] = [];
    (window as unknown as { slides: number[] }).slides = slides;
    const animate = Element.prototype.animate;
    Element.prototype.animate = function slide(this: Element, ...args) {
      const timing = args[1];
      if (typeof timing === "object" && timing.duration === 280) {
        slides.push(1);
      }
      return animate.apply(this, args);
    };
  }, roll);
  await answerApi(page, {
    "GET /puzzles": { data: aBatch() },
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
    ...answerBoardVision(unlocking("play")).answers,
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(PLAY);
  await expect(page.getByRole("heading", { level: 1 })).toBeAttached();
  await page.evaluate(() => document.fonts.ready);
}

const prompt = (page: Page) => page.getByTestId("prompt");
const promptLine = (page: Page) => page.getByTestId("prompt-line");
const count = (page: Page) =>
  page.getByRole("region", { name: "This session" }).getByText(/^\d+ of 20$/);
const feedback = (page: Page) =>
  page
    .getByRole("region", { name: "This session" })
    .locator("p[aria-hidden='true']");
const squareAt = (page: Page, name: string) =>
  page.locator(`[data-square="${name}"]`);
const board = (page: Page) =>
  page.getByRole("group", { name: /^Board seen from/ });
const slides = (page: Page) =>
  page.evaluate(
    () => (window as unknown as { slides: number[] }).slides.length,
  );

const sansOf = (line: number) => lines[line]!.moves.map(([, san]) => san!);
const movesOf = (line: number) =>
  lines[line]!.moves.map(
    ([uci]) => [uci!.slice(0, 2), uci!.slice(2, 4)] as const,
  );
const yours = (side: Side) => (_: unknown, ply: number) =>
  (ply % 2 === 0) === (side === "white");

async function focusedSquare(page: Page) {
  return page.evaluate(
    () => document.activeElement?.getAttribute("data-square") ?? "",
  );
}

async function steer(page: Page, from: string, to: string, side: Side) {
  const sign = side === "white" ? 1 : -1;
  const across = (FILES.indexOf(to[0]!) - FILES.indexOf(from[0]!)) * sign;
  const up = (Number(to[1]) - Number(from[1])) * sign;
  for (let step = 0; step < Math.abs(across); step += 1) {
    await page.keyboard.press(across > 0 ? "ArrowRight" : "ArrowLeft");
  }
  for (let step = 0; step < Math.abs(up); step += 1) {
    await page.keyboard.press(up > 0 ? "ArrowUp" : "ArrowDown");
  }
}

async function byKeyboard(page: Page, from: string, to: string, side: Side) {
  await steer(page, await focusedSquare(page), from, side);
  await expect(squareAt(page, from)).toBeFocused();
  await page.keyboard.press("Enter");
  await steer(page, from, to, side);
  await expect(squareAt(page, to)).toBeFocused();
  await page.keyboard.press("Enter");
}

async function byClicks(page: Page, from: string, to: string) {
  await squareAt(page, from).click();
  await squareAt(page, to).click();
}

async function expectTarget(locator: Locator) {
  const box = await locator.boundingBox();
  expect(box?.width).toBeGreaterThanOrEqual(TARGET);
  expect(box?.height).toBeGreaterThanOrEqual(TARGET);
}

const FOLDS = [
  [375, 812],
  [390, 844],
] as const;
const weightOf = (at: number) => 1 + Math.ceil(lines[at]!.moves.length / 2);
const total = lines.reduce((sum, _, at) => sum + weightOf(at), 0);
const LONGEST = lines.reduce(
  (best, line, at) => (line.name.length > lines[best]!.name.length ? at : best),
  0,
);
const rollFor = (at: number) =>
  (lines.slice(0, at).reduce((sum, _, i) => sum + weightOf(i), 0) +
    weightOf(at) / 2) /
  total;

for (const [width, height] of FOLDS) {
  for (const [what, at] of [
    ["the first line", 0],
    ["the longest line name", LONGEST],
  ] as const) {
    test(`the whole board is above the tab bar on the first screen with ${what}, at ${width} by ${height}`, async ({
      page,
    }) => {
      await open(page, width, height, rollFor(at));
      await expect(promptLine(page)).toContainText(lines[at]!.name);

      expect(await page.evaluate(() => scrollY)).toBe(0);
      const frame = await board(page).evaluate(
        (grid) => grid.parentElement!.getBoundingClientRect().bottom,
      );
      expect(frame).toBeLessThanOrEqual(await barTop(page));
    });
  }
}

test("the keyboard plays the first line as White, then the next line starts as Black", async ({
  page,
}) => {
  await open(page);
  await expect(
    page.getByRole("heading", { level: 1, name: "Play the move" }),
  ).toBeFocused();
  await expect(page).toHaveTitle("Play the move, openings | Chess Coach");
  await expect(promptLine(page)).toHaveText("Italian Game, move 1, as White");
  await expect(prompt(page)).toHaveText("e4");

  await page.keyboard.press("Tab");
  await expect(squareAt(page, "e2")).toBeFocused();

  const sans = sansOf(0).filter(yours("white"));
  const moves = movesOf(0).filter(yours("white"));
  for (const [at, [from, to]] of moves.entries()) {
    await expect(prompt(page)).toHaveText(sans[at]!);
    await byKeyboard(page, from, to, "white");
    await expect(count(page)).toHaveText(`${at + 2} of 20`);
  }

  await expect(feedback(page)).toHaveText("Right.");
  await expect(
    page.getByRole("group", { name: /^Board seen from Black's side/ }),
  ).toBeVisible();
  await expect(prompt(page)).toHaveText("e5");
  await expect(promptLine(page)).toHaveText(
    "Italian Game, Two Knights Defence, move 1, as Black",
  );
  await expect(squareAt(page, "e4")).toHaveAccessibleName("White pawn");

  await byKeyboard(page, "e7", "e5", "black");
  await expect(count(page)).toHaveText("8 of 20");
  await expect(prompt(page)).toHaveText("Nc6");
});

test("clicks play 20 moves across four lines that alternate sides, and the end view says what moved up", async ({
  page,
}) => {
  test.setTimeout(90_000);
  await open(page);
  const sides: Side[] = ["white", "black"];
  let played = 0;

  for (let line = 0; played < 20; line += 1) {
    const side = sides[line % 2]!;
    const sans = sansOf(line).filter(yours(side));
    const moves = movesOf(line).filter(yours(side));
    for (const [at, [from, to]] of moves.entries()) {
      if (played === 20) break;
      await expect(prompt(page)).toHaveText(sans[at]!);
      await byClicks(page, from, to);
      played += 1;
    }
  }

  await expect(page).toHaveURL(/\/board-vision\/done$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Session done." }),
  ).toBeFocused();
  await expect(
    page.getByText("Play the move, openings. 20 of 20 right."),
  ).toBeVisible();
  const moved = page.getByRole("region", { name: "What moved up" });
  await expect(moved).toContainText("Now known2Pawn moves, Piece moves");
  await expect(moved).toContainText("Now learning1Captures");
  await expect(
    page.getByRole("region", { name: "Next session" }),
  ).toContainText("Tomorrow, 2 kinds due.");
  await expect(
    page.getByRole("link", { name: "Another session" }),
  ).toHaveAttribute("href", PLAY);
  await expectReadable(page.getByRole("main"));
});

test("a wrong move shows a dashed red arrow for the try and a blue one for the right move, then plays the right move", async ({
  page,
}) => {
  await open(page);
  await expect(prompt(page)).toHaveText("e4");

  await byClicks(page, "e2", "e3");

  await expect(feedback(page)).toHaveText(
    "Not that one. The blue arrow shows e4.",
  );
  await expect(page.locator('[data-tone="try"]')).toBeVisible();
  await expect(page.locator('[data-tone="answer"]')).toBeVisible();
  await expect(page.locator('[data-tone="try"] [data-halo]')).toBeVisible();
  await expect(count(page)).toHaveText("1 of 20");
  await expectReadable(page.getByRole("main"));

  await expect(page.locator("[data-tone]")).toHaveCount(0);
  await expect(squareAt(page, "e4")).toHaveAccessibleName("White pawn");
  await expect(count(page)).toHaveText("2 of 20");
  await expect(prompt(page)).toHaveText("Nf3");
});

test("the board names squares by what stands on them, and no coordinate reaches the accessibility tree", async ({
  page,
}) => {
  await open(page);

  const tree = await board(page).ariaSnapshot();

  expect(tree).not.toMatch(SQUARE);
  expect(tree.match(/button "White pawn"/g)).toHaveLength(8);
  expect(tree.match(/button "Black pawn"/g)).toHaveLength(8);
  expect(tree.match(/button "Empty square"/g)).toHaveLength(32);
  await squareAt(page, "e2").click();
  expect(await board(page).ariaSnapshot()).toContain(
    'button "White pawn, picked"',
  );
  expect(await board(page).ariaSnapshot()).not.toMatch(SQUARE);
});

test("on a phone the squares and the controls are 44 pixels, the prompt fits and the page does not scroll sideways", async ({
  page,
}) => {
  await open(page, 390, 844);

  await expectTarget(squareAt(page, "a8"));
  await expectTarget(squareAt(page, "h1"));
  await expectTarget(page.getByRole("button", { name: "End session" }));
  await expectTarget(page.getByRole("link", { name: "Board vision" }));
  const fits = await page.evaluate(() => {
    const edge = document.documentElement.clientWidth;
    return [
      "[data-testid='prompt']",
      "[data-testid='prompt-line']",
      "section[aria-label='This session']",
    ].every((selector) => {
      const box = document.querySelector(selector)!.getBoundingClientRect();
      return box.left >= 0 && box.right <= edge;
    });
  });
  expect(fits).toBe(true);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await expectReadable(page.getByRole("main"));

  await byClicks(page, "e2", "e4");
  await expect(count(page)).toHaveText("2 of 20");
  await expect(prompt(page)).toHaveText("Nf3");
});

test("a picked piece and a keyboard-focused square both show a ring", async ({
  page,
}) => {
  await open(page);
  await page.keyboard.press("Tab");
  const ring = await squareAt(page, "e2").evaluate(
    (element) => getComputedStyle(element, "::after").boxShadow,
  );
  expect(ring).not.toBe("none");

  await page.keyboard.press("Enter");

  await expect(squareAt(page, "e2")).toHaveAttribute("data-mark", "selected");
  const picked = await squareAt(page, "e2").evaluate(
    (element) => getComputedStyle(element, "::before").boxShadow,
  );
  expect(picked).not.toBe("none");
});

test("the session loads under the content security policy, with no data URI, even through a wrong move", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await open(page);
  await byClicks(page, "e2", "e3");
  await expect(page.locator('[data-tone="try"]')).toBeVisible();

  const dataUris = await page.evaluate(
    () => document.querySelectorAll("[src^='data:'], [href^='data:']").length,
  );

  expect(dataUris).toBe(0);
  await expectNoViolations(page, violations);
});

test("pieces slide for a moment", async ({ page }) => {
  await open(page);

  await byClicks(page, "e2", "e4");

  await expect.poll(() => slides(page)).toBeGreaterThan(0);
});

test("with reduced motion nothing slides, and the reply still comes", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page);

  await byClicks(page, "e2", "e4");

  await expect(prompt(page)).toHaveText("Nf3");
  expect(await slides(page)).toBe(0);
});
