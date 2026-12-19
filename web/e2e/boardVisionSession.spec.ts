import { expect, test, type Locator, type Page } from "@playwright/test";
import { answerBoardVision, unlockingFor } from "./boardVisionProgress";
import { answerApi } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { aBatch } from "./puzzlesData";
import { expectReadable } from "./readable";
import { answerAuth, seed, signInAs } from "./signedIn";
import { barTop } from "./tabBarPages";

const TARGET = 44;
const FILES = "abcdefgh";
const SQUARE = /\b[a-h][1-8]\b/;
const NAME_LABEL = "The square's name: its letter, then its number";

async function open(page: Page, path: string, width = 1280, height = 900) {
  await page.setViewportSize({ width, height });
  await answerApi(page, {
    "GET /puzzles": { data: aBatch() },
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
    ...answerBoardVision(unlockingFor(path)).answers,
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toBeAttached();
  await page.evaluate(() => document.fonts.ready);
}

const prompt = (page: Page) => page.getByTestId("prompt");
const count = (page: Page) =>
  page.getByRole("region", { name: "This session" }).getByText(/^\d+ of 20$/);
const squareAt = (page: Page, name: string) =>
  page.locator(`[data-square="${name}"]`);
const asked = async (page: Page) => (await prompt(page).textContent()) ?? "";
const marked = async (page: Page) =>
  (await page.locator("[data-mark='target']").getAttribute("data-square")) ??
  "";
const wrongFor = (name: string) => (name === "a1" ? "h8" : "a1");

async function steer(page: Page, from: string, to: string) {
  const across = FILES.indexOf(to[0]!) - FILES.indexOf(from[0]!);
  const up = Number(to[1]) - Number(from[1]);
  for (let step = 0; step < Math.abs(across); step += 1) {
    await page.keyboard.press(across > 0 ? "ArrowRight" : "ArrowLeft");
  }
  for (let step = 0; step < Math.abs(up); step += 1) {
    await page.keyboard.press(up > 0 ? "ArrowUp" : "ArrowDown");
  }
}

async function expectTarget(locator: Locator) {
  const box = await locator.boundingBox();
  expect(box?.width).toBeGreaterThanOrEqual(TARGET);
  expect(box?.height).toBeGreaterThanOrEqual(TARGET);
}

test("the keyboard plays a Find session from the first prompt to the done page", async ({
  page,
}) => {
  await open(page, "/board-vision/session/fw");
  const heading = page.getByRole("heading", {
    level: 1,
    name: "Find the square",
  });
  await expect(heading).toBeFocused();
  await expect(page).toHaveTitle("Find the square, White's side | chrainer.ai");

  await page.keyboard.press("Tab");
  await expect(squareAt(page, "e2")).toBeFocused();

  let cursor = "e2";
  for (let at = 1; at <= 20; at += 1) {
    await expect(count(page)).toHaveText(`${at} of 20`);
    const target = await asked(page);
    await steer(page, cursor, target);
    await expect(squareAt(page, target)).toBeFocused();
    await page.keyboard.press("Enter");
    cursor = target;
  }

  await expect(page).toHaveURL(/\/board-vision\/done$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Session done." }),
  ).toBeFocused();
  await expect(
    page.getByText("Find the square, White's side. 20 of 20 right."),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "What moved up" }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Next session" }),
  ).toContainText(/^Next sessionTomorrow, \d+ squares? due\./);
  await expect(page.getByText("Progress saved.")).toBeVisible();
  await expect(page.getByText(/coming soon/i)).toHaveCount(0);

  await page.getByRole("link", { name: "Another session" }).click();
  await expect(page).toHaveURL(/\/board-vision\/session\/fw$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Find the square" }),
  ).toBeFocused();
});

test("a miss shows the right square with its name, comes back three prompts later, and the squares never say their names", async ({
  page,
}) => {
  await open(page, "/board-vision/session/fw");
  const first = await asked(page);
  const wrong = wrongFor(first);

  await squareAt(page, wrong).click();

  await expect(squareAt(page, first)).toHaveAttribute("data-mark", "flash");
  await expect(squareAt(page, first)).toContainText(first);
  await expect(squareAt(page, wrong)).toHaveAttribute("data-mark", "wrong");
  await expect(
    page.getByText(`Missed. That was ${first}. It comes back in a moment.`),
  ).toBeVisible();
  const board = page.getByRole("group", {
    name: /^Board seen from White's side/,
  });
  const snapshot = await board.ariaSnapshot();
  expect(snapshot.match(/button "Square"/g)).toHaveLength(64);
  expect(snapshot).not.toMatch(SQUARE);

  await expect(prompt(page)).not.toHaveText(first);
  await squareAt(page, await asked(page)).click();
  await squareAt(page, await asked(page)).click();
  await expect(count(page)).toHaveText("4 of 20");
  await expect(prompt(page)).toHaveText(first);
});

test("a right answer says Right. and a Find prompt reads clearly with the flash showing", async ({
  page,
}) => {
  await open(page, "/board-vision/session/fw");
  const first = await asked(page);

  await squareAt(page, wrongFor(first)).click();
  await expect(squareAt(page, first)).toHaveAttribute("data-mark", "flash");
  await expectReadable(page.getByRole("main"));

  await expect(prompt(page)).not.toHaveText(first);
  await squareAt(page, await asked(page)).click();
  await expect(page.getByText("Right.", { exact: true })).toBeVisible();
});

test("Name the square takes the letter then the number from the keyboard, with no name in the accessibility tree", async ({
  page,
}) => {
  await open(page, "/board-vision/session/nw");
  await expect(
    page.getByRole("heading", { level: 1, name: "Name the square" }),
  ).toBeFocused();
  const target = await marked(page);
  const tree = await page.getByRole("main").ariaSnapshot();
  expect(tree).not.toMatch(SQUARE);
  await expect(
    page.getByRole("img", { name: /^Board with one square marked/ }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Square" })).toHaveCount(0);

  await page.keyboard.type(target);

  await expect(page.getByText("Right.", { exact: true })).toBeVisible();
  await expect(count(page)).toHaveText("2 of 20");

  const second = await marked(page);
  const wrong = wrongFor(second);
  await page.keyboard.type(wrong);
  await expect(
    page.getByText(`Missed. That was ${second}. It comes back in a moment.`),
  ).toBeVisible();
  await expect(squareAt(page, second)).toContainText(second);
  await expect(page.getByLabel(NAME_LABEL)).toHaveValue(wrong);
  await expect(count(page)).toHaveText("3 of 20");
  await expect(page.getByLabel(NAME_LABEL)).toHaveValue("");
});

test("Name the square on a phone is four choices, each a 44 pixel target, and the squares are 44 pixels too", async ({
  page,
}) => {
  await open(page, "/board-vision/session/nw", 390, 844);
  await expect(page.getByLabel(NAME_LABEL)).toHaveCount(0);
  const group = page.getByRole("group", { name: "Pick the square's name" });
  const choices = group.getByRole("button");
  await expect(choices).toHaveCount(4);
  for (const choice of await choices.all()) await expectTarget(choice);
  const target = await marked(page);
  expect(await choices.allTextContents()).toContain(target);
  await expect(page.getByText("Pick its name below.")).toBeVisible();

  const wrong = (await choices.allTextContents()).find(
    (name) => name !== target,
  )!;
  await group.getByRole("button", { name: wrong, exact: true }).click();
  await expect(
    page.getByText(`Missed. That was ${target}. It comes back in a moment.`),
  ).toBeVisible();
  await expect(squareAt(page, target)).toContainText(target);

  await expect(count(page)).toHaveText("2 of 20");
  const next = await marked(page);
  await page
    .getByRole("group", { name: "Pick the square's name" })
    .getByRole("button", { name: next, exact: true })
    .click();
  await expect(page.getByText("Right.", { exact: true })).toBeVisible();
});

test("on a phone the Find squares are at least 44 pixels, and the page does not scroll sideways", async ({
  page,
}) => {
  await open(page, "/board-vision/session/fb", 390, 844);

  const squares = page.locator("[data-square]");
  await expect(squares).toHaveCount(64);
  await expectTarget(squares.first());
  await expectTarget(squares.last());
  await expectTarget(page.getByRole("button", { name: "End session" }));
  await expectTarget(page.getByRole("link", { name: "Board vision" }));
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  expect(
    await page
      .getByRole("group", { name: /^Board seen from Black's side/ })
      .getByRole("button")
      .first()
      .getAttribute("data-square"),
  ).toBe("h1");
});

const PHONES = [
  [360, 800],
  [375, 812],
  [390, 844],
] as const;

const boardOf = (page: Page) =>
  page
    .locator("[data-square]")
    .first()
    .evaluate((square) => {
      const frame =
        square.parentElement!.parentElement!.getBoundingClientRect();
      return { left: frame.left, right: frame.right, bottom: frame.bottom };
    });

for (const step of ["fw", "nw", "play"] as const) {
  for (const [width, height] of PHONES) {
    test(`the ${step} board has squares of at least 44 pixels and fits the width, at ${width} by ${height}`, async ({
      page,
    }) => {
      await open(page, `/board-vision/session/${step}`, width, height);

      const squares = page.locator("[data-square]");
      await expect(squares).toHaveCount(64);
      await expectTarget(squares.first());
      await expectTarget(squares.last());
      const board = await boardOf(page);
      expect(board.left).toBeGreaterThanOrEqual(0);
      expect(board.right).toBeLessThanOrEqual(width);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
    });
  }
}

for (const step of ["fw", "nw"] as const) {
  for (const [width, height] of PHONES) {
    test(`the ${step} board is above the tab bar on the first screen, at ${width} by ${height}`, async ({
      page,
    }) => {
      await open(page, `/board-vision/session/${step}`, width, height);
      await expect(page.locator("[data-square]")).toHaveCount(64);

      expect(await page.evaluate(() => scrollY)).toBe(0);
      expect((await boardOf(page)).bottom).toBeLessThanOrEqual(
        await barTop(page),
      );
    });
  }
}

test("the check and the practice mix squares from both sides, and a miss in a check goes back into practice", async ({
  page,
}) => {
  await open(page, "/board-vision/session/check");
  await expect(
    page.getByRole("heading", { level: 1, name: "2-minute check" }),
  ).toBeFocused();
  await expect(
    page.getByText("Squares from both sides. 20 prompts, no clock."),
  ).toBeVisible();
  await expectReadable(page.getByRole("main"));

  await page.getByRole("button", { name: "End session" }).click();

  await expect(
    page.getByRole("heading", { level: 1, name: "Session ended." }),
  ).toBeFocused();
  await expect(
    page.getByRole("region", { name: "Back into practice" }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Another session" }),
  ).toHaveAttribute("href", "/board-vision/session/mix");
  await expectReadable(page.getByRole("main"));
});

for (const kind of ["check", "mix"] as const) {
  test(`after a miss in the ${kind}, Another session starts the step that needs the work`, async ({
    page,
  }) => {
    await page.addInitScript(() => {
      Math.random = () => 0;
    });
    await open(page, `/board-vision/session/${kind}`);
    await squareAt(page, wrongFor(await asked(page))).click();

    await page.getByRole("button", { name: "End session" }).click();
    await expect(
      page.getByRole("heading", { level: 1, name: "Session ended." }),
    ).toBeFocused();
    await page.getByRole("link", { name: "Another session" }).click();

    await expect(page).toHaveURL(/\/board-vision\/session\/fw$/);
    await expect(
      page.getByRole("heading", { level: 1, name: "Find the square" }),
    ).toBeFocused();
    await expect(page.getByText(/^This step opens after/)).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: "End session" }),
    ).toBeVisible();
    await expect(squareAt(page, "e2")).toBeVisible();
  });
}

test("the end view reads clearly and its actions are 44 pixel targets on a phone", async ({
  page,
}) => {
  await open(page, "/board-vision/session/fw", 390, 844);
  const first = await asked(page);
  await squareAt(page, first).click();
  await page.getByRole("button", { name: "End session" }).click();

  await expect(
    page.getByRole("heading", { level: 1, name: "Session ended." }),
  ).toBeFocused();
  await expectTarget(page.getByRole("link", { name: "Back to Board vision" }));
  await expectTarget(page.getByRole("link", { name: "Another session" }));
  await expectReadable(page.getByRole("main"));
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});

test("a session loads under the content security policy, with no data URI and no inline style string", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await open(page, "/board-vision/session/fw");
  await squareAt(page, wrongFor(await asked(page))).click();

  const facts = await page.evaluate(() => ({
    dataUris: document.querySelectorAll("[src^='data:'], [href^='data:']")
      .length,
    inlineStyles: document.querySelectorAll("main [style]").length,
  }));

  expect(facts).toEqual({ dataUris: 0, inlineStyles: 0 });
  await expectNoViolations(page, violations);
});

test("a keyboard-focused square shows a ring on the board", async ({
  page,
}) => {
  await open(page, "/board-vision/session/fw");
  await page.keyboard.press("Tab");

  const focused = squareAt(page, "e2");
  await expect(focused).toBeFocused();
  const ring = await focused.evaluate(
    (element) => getComputedStyle(element, "::after").boxShadow,
  );
  expect(ring).not.toBe("none");
});

test("with reduced motion a pick still changes colour, and nothing moves", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page, "/board-vision/session/fw");
  const first = await asked(page);

  await squareAt(page, wrongFor(first)).click();

  await expect(squareAt(page, first)).toHaveAttribute("data-mark", "flash");
  const transition = await squareAt(page, first).evaluate(
    (element) => getComputedStyle(element, "::before").transitionProperty,
  );
  expect(transition).toBe("none");
});
