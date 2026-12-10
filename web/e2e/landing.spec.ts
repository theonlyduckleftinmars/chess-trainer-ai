import { expect, test, type Page } from "@playwright/test";
import { APP_NAME } from "../src/lib/appName.ts";
import { watchForViolations, expectNoViolations } from "./policy";
import { expectReadable } from "./readable";

const FADE_MS = 260;
const ANSWERS = {
  1100: "Players near 1100 most often play Bg5 (31%). Also b4 (18%), h3 (11%).",
  1500: "Players near 1500 most often play b4 (22%). Also Ne1 (19%), Bg5 (19%).",
  1900: "Players near 1900 most often play Ne1 (50%). Also b4 (29%), Nd2 (5%).",
};

function answer(page: Page) {
  return page.getByText(/^Players near \d+ most often play/);
}

for (const width of [320, 375, 820, 1280]) {
  test(`the landing page never scrolls sideways at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/");
    await expect(page.getByRole("radio", { name: "1500" })).toBeChecked();

    const [scrollWidth, clientWidth] = await page.evaluate(() => [
      document.documentElement.scrollWidth,
      document.documentElement.clientWidth,
    ]);
    expect(scrollWidth).toBe(clientWidth);
  });
}

test("the goal switch works by keyboard, and the answer and board follow it", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await page.goto("/");
  const board = page.getByRole("img", { name: /^Chess board\./ });
  await expect(board.locator("svg").first()).toBeVisible();
  await expect(answer(page)).toHaveText(ANSWERS[1500]);

  await page.getByRole("radio", { name: "1500" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "1900" })).toBeChecked();
  await expect(answer(page)).toHaveText(ANSWERS[1900]);
  await expect(board).toHaveAttribute("aria-label", /arrow shows Ne1,/);

  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("radio", { name: "1100" })).toBeChecked();
  await expect(answer(page)).toHaveText(ANSWERS[1100]);
  await expect(board).toHaveAttribute("aria-label", /arrow shows Bg5,/);

  await expectReadable(page.locator("main"));
  await expectNoViolations(page, violations);
});

test("the answer fades for 260 ms after a pick, not on load", async ({
  page,
}) => {
  await page.goto("/");
  await expect(answer(page)).toBeVisible();
  const running = () =>
    answer(page).evaluate((element) =>
      element
        .getAnimations()
        .map((a) => a.effect?.getComputedTiming().duration),
    );

  expect(await running()).toEqual([]);

  await page.locator("label", { hasText: "1900" }).click();
  await expect(answer(page)).toHaveText(ANSWERS[1900]);

  expect(await running()).toEqual([FADE_MS]);
});

test("the answer does not fade under reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(answer(page)).toBeVisible();

  await page.locator("label", { hasText: "1100" }).click();
  await expect(answer(page)).toHaveText(ANSWERS[1100]);

  expect(
    await answer(page).evaluate((element) => element.getAnimations().length),
  ).toBe(0);
});

test("a link in How it works brings its chapter into view", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/");

  await page
    .getByRole("main")
    .getByRole("link", { name: "Know your openings" })
    .click();

  const heading = page.getByRole("heading", { name: "Know your openings" });
  await expect(heading).toBeInViewport();
  await expect(page).toHaveURL(/#know-openings$/);
});

for (const chunk of ["Board", "DemoBoard"]) {
  for (const width of [375, 1280]) {
    test(`a ${chunk} chunk that cannot load leaves the landing page usable, with the board's room kept, at ${width} pixels`, async ({
      page,
      context,
    }) => {
      const violations = await watchForViolations(page);
      const normal = await context.newPage();
      await normal.setViewportSize({ width, height: 800 });
      await normal.goto("/");
      const board = await normal
        .getByRole("img", { name: /^Chess board\./ })
        .boundingBox();
      await normal.close();

      await page.route(`**/assets/${chunk}-*.js`, (route) => route.abort());
      await page.setViewportSize({ width, height: 800 });
      await page.goto("/");

      const note = page.getByText("The board did not load.");
      await expect(note).toBeVisible();
      const room = await note.locator("..").boundingBox();
      expect(room?.width).toBeCloseTo(board?.width ?? -1, 0);
      expect(room?.height).toBeCloseTo(board?.height ?? -1, 0);
      await expect(
        page.getByRole("heading", { name: "Something went wrong" }),
      ).toHaveCount(0);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(
        "Review your games against your own goal",
      );
      const main = page.getByRole("main");
      await expect(
        main.getByRole("link", { name: "Create a free account" }),
      ).toHaveCount(2);
      await expect(answer(page)).toHaveText(ANSWERS[1500]);

      await page.locator("label", { hasText: "1900" }).click();
      await expect(page.getByRole("radio", { name: "1900" })).toBeChecked();
      await expect(answer(page)).toHaveText(ANSWERS[1900]);
      await expectReadable(main);
      await expectNoViolations(page, violations);
    });
  }
}

test("an error page on the landing route keeps the gutter and top padding of the other routes", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto("/sign-in");
  const sign = await page.getByRole("heading", { level: 1 }).boundingBox();
  const bar = await page.getByRole("banner").boundingBox();

  await page.addInitScript((name) => {
    const title = Object.getOwnPropertyDescriptor(Document.prototype, "title");
    Object.defineProperty(document, "title", {
      configurable: true,
      get: () => title?.get?.call(document),
      set: (value) => {
        if (value === name) throw new Error("the landing page failed");
        title?.set?.call(document, value);
      },
    });
  }, APP_NAME);
  await page.goto("/");

  const heading = page.getByRole("heading", { name: "Something went wrong" });
  await expect(heading).toBeVisible();
  const error = await heading.boundingBox();
  const barHere = await page.getByRole("banner").boundingBox();
  expect(error?.x).toBe(sign?.x);
  expect((error?.y ?? 0) - ((barHere?.y ?? 0) + (barHere?.height ?? 0))).toBe(
    (sign?.y ?? 0) - ((bar?.y ?? 0) + (bar?.height ?? 0)),
  );
});

test("the landing route runs edge to edge while the other routes keep their frame", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  const frame = async (path: string) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    return page.getByRole("main").evaluate((main) => {
      const { paddingLeft, maxWidth } = getComputedStyle(main);
      const { x, width } = main.getBoundingClientRect();
      return { paddingLeft, maxWidth, x, width };
    });
  };

  expect(await frame("/")).toEqual({
    paddingLeft: "0px",
    maxWidth: "none",
    x: 0,
    width: 1280,
  });
  expect(await frame("/sign-in")).toEqual({
    paddingLeft: "24px",
    maxWidth: "672px",
    x: 304,
    width: 672,
  });
});
