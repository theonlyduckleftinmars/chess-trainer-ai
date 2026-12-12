import { expect, test, type Locator, type Page } from "@playwright/test";
import review from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import {
  aBatch,
  aPuzzle,
  attemptBodies,
  openPuzzles,
  showFirstPuzzle,
  wrong,
} from "./puzzlesData";
import { bar, BAR, barTop, LG, more, openAt, PAGES } from "./tabBarPages";

const SIZES = [
  [320, 568],
  [375, 667],
  [568, 320],
] as const;
const BAR_PX = 72;
const FOOTER_PX = 32;
const SETTLE_MS = 300;
const STEPS = 8;
const ROOK_ON_E3 = "k7/8/8/8/8/4R3/8/4K3 w - - 0 1";

const html = (page: Page) =>
  page.evaluate(() => {
    const root = getComputedStyle(document.documentElement);
    const footer = getComputedStyle(document.querySelector("footer")!);
    return {
      scrollPadding: root.scrollPaddingBottom,
      endPadding: footer.paddingBottom,
    };
  });

async function settled(page: Page) {
  let last = -1;
  await expect
    .poll(async () => {
      const now = await page.evaluate(() => scrollY);
      const steady = now === last;
      last = now;
      await page.waitForTimeout(SETTLE_MS);
      return steady;
    })
    .toBe(true);
}

async function scrollToEnd(page: Page) {
  let height = -1;
  await expect
    .poll(async () => {
      const now = await page.evaluate(
        () => document.documentElement.scrollHeight,
      );
      const steady = now === height;
      height = now;
      await page.waitForTimeout(SETTLE_MS);
      return steady;
    })
    .toBe(true);
  await page.evaluate(() => scrollTo(0, document.documentElement.scrollHeight));
  await settled(page);
  expect(
    await page.evaluate(
      () =>
        scrollY + innerHeight >= document.documentElement.scrollHeight - 0.5,
    ),
  ).toBe(true);
}

const putUnderBar = (plate: Locator) =>
  plate.evaluate((node) =>
    scrollBy(0, node.getBoundingClientRect().bottom - innerHeight),
  );

async function expectAboveBar(page: Page, target: Locator) {
  await settled(page);
  const box = await target.boundingBox();
  const top = await barTop(page);
  expect(box, "the target has a box").not.toBeNull();
  expect(box!.y).toBeGreaterThanOrEqual(0);
  expect(box!.y + box!.height).toBeLessThanOrEqual(top + 0.5);
}

for (const [name, path] of PAGES) {
  for (const [width, height] of SIZES) {
    test(`everything on ${name} scrolls fully above the bar, at ${width} by ${height}`, async ({
      page,
    }) => {
      await openAt(page, path, { width, height });
      await scrollToEnd(page);

      const top = await barTop(page);
      const below = await page.evaluate((limit) => {
        return [...document.querySelectorAll("main *, footer *")]
          .filter((element) => {
            const box = element.getBoundingClientRect();
            return (
              box.width > 0 &&
              box.height > 0 &&
              element.checkVisibility() &&
              box.bottom > limit + 0.5
            );
          })
          .map(
            (element) =>
              `${element.localName} ${element.textContent?.slice(0, 20)}`,
          );
      }, top);
      expect(below).toEqual([]);
      const credit = await page.locator("footer p").boundingBox();
      expect(credit!.y + credit!.height).toBeLessThanOrEqual(top);
    });
  }
}

for (const [width, height] of [
  [320, 568],
  [375, 667],
] as const) {
  test(`the result of a tapped move lands fully above the bar, at ${width} by ${height}`, async ({
    page,
  }) => {
    await openPuzzles(page, { width, height, attempt: { data: wrong } });
    const plate = await showFirstPuzzle(page);
    await plate.evaluate((node) => node.scrollIntoView({ block: "end" }));

    await page.locator("[data-tap='f3']").click();
    await page.locator("[data-tap='e5']").click();

    await expectAboveBar(page, page.getByText(/^Not quite\./));
  });

  test(`the failed-check notice lands fully above the bar, at ${width} by ${height}`, async ({
    page,
  }) => {
    await openPuzzles(page, {
      width,
      height,
      attempt: {
        status: 429,
        data: null,
        error: "daily_puzzle_check_limit",
        headers: { "retry-after": "3600" },
      },
    });
    const plate = await showFirstPuzzle(page);
    await plate.evaluate((node) => node.scrollIntoView({ block: "end" }));

    await page.locator("[data-tap='f3']").click();
    await page.locator("[data-tap='e5']").click();

    await expectAboveBar(page, page.getByRole("alert"));
  });
}

test("the mistake panel's pager is above the bar when the board's top is at the top of the screen, at 375 by 812", async ({
  page,
}) => {
  await openAt(page, `/games/${review.id}`, { width: 375, height: 812 });
  await page
    .getByRole("img", { name: /^Chess board\./ })
    .evaluate((node) => scrollBy(0, node.getBoundingClientRect().top));
  await settled(page);

  await expectAboveBar(
    page,
    page.getByRole("button", { name: "Next mistake" }),
  );
  await expectAboveBar(
    page,
    page.getByRole("button", { name: "Previous mistake" }),
  );
  const pager = await page
    .getByRole("button", { name: "Next mistake" })
    .boundingBox();
  const key = await page
    .locator("div[aria-hidden='true']", { hasText: "Better move" })
    .filter({ visible: true })
    .boundingBox();
  expect(pager && key, "the pager and the key have boxes").toBeTruthy();
  expect(key!.y).toBeGreaterThan(pager!.y + pager!.height);
});

for (const [name, path] of PAGES.slice(0, 6)) {
  test(`a Tab walk through ${name} at 320 by 568 never leaves a focused element under the bar`, async ({
    page,
  }) => {
    await openAt(page, path, { width: 320, height: 568 });
    await page.evaluate(() => (document.activeElement as HTMLElement).blur());

    const under: string[] = [];
    let reached = 0;
    for (let step = 0; step < 80; step += 1) {
      await page.keyboard.press("Tab");
      const where = await page.evaluate((selector) => {
        const focused = document.activeElement as HTMLElement;
        const barBox = document
          .querySelector(selector)!
          .getBoundingClientRect();
        if (focused === document.body) return null;
        if (document.querySelector(selector)!.contains(focused)) return "bar";
        const box = focused.getBoundingClientRect();
        const tall = box.height > barBox.top;
        const hidden = tall
          ? box.top > 1 || box.bottom < barBox.top - 1
          : box.top < 0 || box.bottom > barBox.top + 0.5;
        return hidden
          ? `${focused.localName} ${focused.textContent?.slice(0, 20)}`
          : "clear";
      }, BAR);
      if (where === null) break;
      if (where === "clear") reached += 1;
      else if (where !== "bar") under.push(where);
    }
    expect(reached).toBeGreaterThan(0);
    expect(under).toEqual([]);
  });
}

test("tabbing out of More lands on the page clear of the bar, with the panel closed", async ({
  page,
}) => {
  await openAt(page, "/weaknesses", { width: 320, height: 568 });
  await more(page).focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");

  await expect(more(page)).toHaveAttribute("aria-expanded", "false");
  const focused = page.locator("main :focus");
  await expect(focused).toHaveCount(1);
  await expectAboveBar(page, focused);
});

test("a tab and a link in More are on top of the board under them, at 320 by 568", async ({
  page,
}) => {
  await openPuzzles(page, { width: 320, height: 568 });
  const plate = await showFirstPuzzle(page);
  await putUnderBar(plate);
  await settled(page);
  const tops = (selector: string) =>
    page.evaluate((query) => {
      return [...document.querySelectorAll<HTMLElement>(query)].map(
        (target) => {
          const box = target.getBoundingClientRect();
          const hit = document.elementFromPoint(
            box.left + box.width / 2,
            box.top + box.height / 2,
          );
          return hit?.closest("a, button") === target;
        },
      );
    }, selector);

  expect(await tops(`${BAR} > a, ${BAR} > div > button`)).toEqual(
    Array(5).fill(true),
  );
  await more(page).click();
  expect(await tops(`${BAR} a`)).toEqual(Array(6).fill(true));
});

test("the panel of More is on top of the board under it, at 320 by 568", async ({
  page,
}) => {
  await openPuzzles(page, { width: 320, height: 568 });
  const plate = await showFirstPuzzle(page);
  await putUnderBar(plate);
  await more(page).click();

  const covered = await page.evaluate(() => {
    const panel = document.querySelector<HTMLElement>(
      "nav[data-tab-bar] button",
    )!.nextElementSibling!;
    const box = panel.getBoundingClientRect();
    const plateBox = document
      .querySelector('[role="img"][aria-label^="Chess board"]')!
      .getBoundingClientRect();
    const hit = document.elementFromPoint(box.left + 4, box.top + 4);
    return {
      over: box.top > plateBox.top && box.bottom < plateBox.bottom,
      top: panel.contains(hit),
    };
  });
  expect(covered).toEqual({ over: true, top: true });
});

test.describe("a piece dragged on the puzzle board, at 320 pixels", () => {
  const sent = (calls: Parameters<typeof attemptBodies>[0]) =>
    attemptBodies(calls).map((body) => body.move);

  async function open(page: Page) {
    const puzzle = aPuzzle({
      fen: ROOK_ON_E3,
      your_color: "white",
      hint_square: "e3",
      previous_move: null,
      previous_san: null,
    });
    const { calls } = await openPuzzles(page, {
      batches: [aBatch([puzzle])],
      attempt: { data: wrong },
      width: 320,
      height: 568,
      list: false,
    });
    const plate = await showFirstPuzzle(page);
    return { plate, calls };
  }

  async function centre(page: Page, square: string) {
    const box = await page.locator(`[data-square="${square}"]`).boundingBox();
    if (!box) throw new Error(`no square ${square}`);
    return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  }

  async function drag(page: Page, from: string, to: string) {
    const start = await centre(page, from);
    const end = await centre(page, to);
    await page.mouse.move(start.x, start.y);
    await page.mouse.down();
    await page.mouse.move(end.x, end.y, { steps: STEPS });
    await page.mouse.up();
    return end;
  }

  test("released over the bar counts as off the board and sends nothing", async ({
    page,
  }) => {
    const { plate, calls } = await open(page);
    await putUnderBar(plate);
    const top = await barTop(page);
    expect((await centre(page, "e3")).y).toBeLessThan(top);

    const end = await drag(page, "e3", "e2");
    await page.waitForTimeout(SETTLE_MS);

    expect(end.y).toBeGreaterThan(top);
    expect(sent(calls)).toEqual([]);
    await expect(
      page.locator('[data-square="e3"] [data-piece]'),
    ).toHaveAttribute("data-piece", "wR");
  });

  test("the same drop with the board clear of the bar sends the move", async ({
    page,
  }) => {
    const { plate, calls } = await open(page);
    await plate.evaluate((node) => node.scrollIntoView({ block: "center" }));
    const top = await barTop(page);

    const end = await drag(page, "e3", "e2");

    expect(end.y).toBeLessThan(top);
    await expect.poll(() => sent(calls)).toEqual(["e3e2"]);
  });
});

test("the end padding and the root scroll padding are there below 1024 pixels only when the bar shows", async ({
  page,
}) => {
  await openAt(page, "/games", { width: 320, height: 568 });
  const phone = await html(page);
  await page.setViewportSize({ width: LG - 1, height: 568 });
  const below = await html(page);
  await page.setViewportSize({ width: LG, height: 568 });
  const wide = await html(page);

  expect({ phone, below, wide }).toEqual({
    phone: {
      scrollPadding: `${BAR_PX}px`,
      endPadding: `${FOOTER_PX + BAR_PX}px`,
    },
    below: {
      scrollPadding: `${BAR_PX}px`,
      endPadding: `${FOOTER_PX + BAR_PX}px`,
    },
    wide: { scrollPadding: "auto", endPadding: `${FOOTER_PX}px` },
  });
});

test("a signed-out page has neither the end padding nor the root scroll padding, at 320 pixels", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 568 });
  await page.goto("/sign-in");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  expect(await html(page)).toEqual({
    scrollPadding: "auto",
    endPadding: `${FOOTER_PX}px`,
  });
});

test("one rem custom property sets the bar's height, the end padding and the root scroll padding", async ({
  page,
}) => {
  await openAt(page, "/games", { width: 320, height: 568 });
  const read = () =>
    page.evaluate((selector) => {
      const barBox = document.querySelector(selector)!.getBoundingClientRect();
      const root = getComputedStyle(document.documentElement);
      return {
        property: root.getPropertyValue("--tab-bar-height").trim(),
        bar: barBox.height,
        scrollPadding: root.scrollPaddingBottom,
        endPadding: getComputedStyle(document.querySelector("footer")!)
          .paddingBottom,
      };
    }, BAR);

  expect(await read()).toEqual({
    property: "4.5rem",
    bar: BAR_PX,
    scrollPadding: `${BAR_PX}px`,
    endPadding: `${FOOTER_PX + BAR_PX}px`,
  });

  await page.evaluate(() =>
    document.documentElement.style.setProperty("--tab-bar-height", "6rem"),
  );

  expect(await read()).toEqual({
    property: "6rem",
    bar: 96,
    scrollPadding: "96px",
    endPadding: `${FOOTER_PX + 96}px`,
  });
});

test("the bottom bar does not print", async ({ page }) => {
  await openAt(page, "/games", { width: 320, height: 568 });
  await expect(bar(page)).toBeVisible();

  await page.emulateMedia({ media: "print" });

  await expect(bar(page)).toBeHidden();
  expect((await html(page)).endPadding).toBe(`${FOOTER_PX}px`);
});

async function withInsets(page: Page, insets: Record<string, number>) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setSafeAreaInsetsOverride", {
    insets: { top: 0, bottom: 0, left: 0, right: 0, ...insets },
  });
}

for (const [size, insets] of [
  [{ width: 390, height: 844 }, { bottom: 34 }],
  [
    { width: 568, height: 320 },
    { left: 47, right: 47, bottom: 21 },
  ],
] as const) {
  test(`the bar clears the home indicator and the notch, and the text clears the notch, at ${size.width} by ${size.height}`, async ({
    page,
  }) => {
    await withInsets(page, insets);
    await openAt(page, "/settings", size);
    await more(page).click();
    const left = "left" in insets ? insets.left : 0;
    const right = "right" in insets ? insets.right : 0;

    const seen = await page.evaluate((selector) => {
      const nav = document.querySelector(selector)!;
      const box = nav.getBoundingClientRect();
      const tabs = [
        ...nav.querySelectorAll(":scope > a, :scope > div > button"),
      ].map((tab) => tab.getBoundingClientRect());
      const panel = nav
        .querySelector("button")!
        .nextElementSibling!.getBoundingClientRect();
      const body = getComputedStyle(document.body);
      const root = getComputedStyle(document.documentElement);
      const first = document.querySelector("header a")!.getBoundingClientRect();
      const out = document
        .querySelector("header button")!
        .getBoundingClientRect();
      return {
        bar: [box.height, box.bottom - innerHeight],
        tabsLeft: Math.min(...tabs.map((tab) => tab.left)),
        tabsRight: Math.max(...tabs.map((tab) => tab.right)) - innerWidth,
        tabsBottom: Math.max(...tabs.map((tab) => tab.bottom)) - innerHeight,
        panelRight: panel.right - innerWidth,
        bodyPadding: [body.paddingLeft, body.paddingRight],
        wordmark: first.left,
        signOut: out.right - innerWidth,
        scrollPadding: root.scrollPaddingBottom,
        endPadding: getComputedStyle(document.querySelector("footer")!)
          .paddingBottom,
      };
    }, BAR);

    const bottom = insets.bottom;
    expect(seen.bar).toEqual([BAR_PX + bottom, 0]);
    expect(seen.tabsLeft).toBeGreaterThanOrEqual(left);
    expect(seen.tabsRight).toBeLessThanOrEqual(-right);
    expect(seen.tabsBottom).toBeLessThanOrEqual(-bottom);
    expect(seen.panelRight).toBeLessThanOrEqual(-right);
    expect(seen.bodyPadding).toEqual([`${left}px`, `${right}px`]);
    expect(seen.wordmark).toBeGreaterThanOrEqual(left);
    expect(seen.signOut).toBeLessThanOrEqual(-right);
    expect(seen.scrollPadding).toBe(`${BAR_PX + bottom}px`);
    expect(seen.endPadding).toBe(`${FOOTER_PX + BAR_PX + bottom}px`);
  });
}
