import { expect, test, type Page } from "@playwright/test";
import review from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { detailWidest } from "./botGamesData";
import { bar, BAR, LG, mainNav, more, openAt } from "./tabBarPages";

const PHONE = { width: 375, height: 667 };
const WIDE = { width: 1280, height: 800 };
const WIDTHS = [320, 375, 414, 568, 768, 1023, 1024, 1280, 1920];

const wideLinks = [
  ["Games", "/games", "Your games"],
  ["Puzzles", "/puzzles", "Practice puzzles"],
  ["Weak spots", "/weaknesses", "Your weak spots"],
  ["Bots", "/bot-games", "Bot games"],
  ["Repertoire", "/repertoire", "Your repertoire"],
  ["Settings", "/settings", "Settings"],
] as const;
const tabs = wideLinks.slice(0, 4);
const inMore = wideLinks.slice(4);

const heading = (page: Page) => page.getByRole("heading", { level: 1 });
const link = (page: Page, name: string) =>
  mainNav(page).getByRole("link", { name, exact: true });

async function expectCurrent(page: Page, current: string | null) {
  for (const [name] of wideLinks) {
    const target = link(page, name);
    if ((await target.count()) === 0) continue;
    if (name === current) {
      await expect(target).toHaveAttribute("aria-current", "page");
    } else {
      await expect(target).not.toHaveAttribute("aria-current");
    }
  }
}

test("every destination is reachable from the top bar at 1280 and is marked as the current page", async ({
  page,
}) => {
  await openAt(page, "/games", WIDE);

  for (const [name, path, title] of wideLinks) {
    await link(page, name).click();

    await expect(page).toHaveURL(new RegExp(`${path}$`));
    await expect(heading(page)).toHaveText(title);
    await expectCurrent(page, name);
  }
  await expect(mainNav(page).getByRole("link")).toHaveText(
    wideLinks.map(([name]) => name),
  );
});

test("every destination is reachable from the bottom bar at 375, with Repertoire and Settings through More", async ({
  page,
}) => {
  await openAt(page, "/games", PHONE);

  for (const [name, path, title] of tabs) {
    await link(page, name).click();

    await expect(page).toHaveURL(new RegExp(`${path}$`));
    await expect(heading(page)).toHaveText(title);
    await expectCurrent(page, name);
    await expect(more(page)).toHaveAttribute("data-current", "false");
    await expect(more(page)).toHaveAccessibleName("More");
  }

  for (const [name, path, title] of inMore) {
    await more(page).click();
    await link(page, name).click();

    await expect(page).toHaveURL(new RegExp(`${path}$`));
    await expect(heading(page)).toHaveText(title);
    await expect(more(page)).toHaveAttribute("aria-expanded", "false");
    await expect(more(page)).toHaveAttribute("data-current", "true");
    await expect(more(page)).toHaveAccessibleName(
      "More (current page is in More)",
    );
    await expect(more(page)).not.toHaveAttribute("aria-current");
    await more(page).click();
    await expectCurrent(page, name);
    await more(page).click();
    for (const [other] of tabs) {
      await expect(link(page, other)).not.toHaveAttribute("aria-current");
    }
  }
});

for (const [size, layout] of [
  [WIDE, "top bar"],
  [PHONE, "bottom bar"],
] as const) {
  test(`the ${layout} marks Games on a reviewed game and Bots on a bot game`, async ({
    page,
  }) => {
    await openAt(page, `/games/${review.id}`, size);
    await expectCurrent(page, "Games");

    await page.goto(`/bot-games/${detailWidest.id}`);
    await expect(heading(page)).toBeVisible();
    await expectCurrent(page, "Bots");
  });
}

for (const width of WIDTHS) {
  test(`one Main navigation and one copy of each destination link show at ${width} pixels, with the band a banner`, async ({
    page,
  }) => {
    await openAt(page, "/games", { width, height: 800 });
    const wide = width >= LG;
    if (!wide) await more(page).click();

    await expect(mainNav(page)).toHaveCount(1);
    await expect(page.getByRole("banner")).toHaveCount(1);
    await expect(page.getByRole("banner").getByRole("navigation")).toHaveCount(
      wide ? 1 : 0,
    );
    for (const [name] of wideLinks) {
      await expect(
        page
          .getByRole("banner")
          .or(mainNav(page))
          .getByRole("link", { name, exact: true }),
      ).toHaveCount(1);
    }
    await expect(
      page.getByRole("banner").getByRole("button", { name: "Sign out" }),
    ).toBeVisible();
    await expect(bar(page)).toHaveCount(1);
    await expect(bar(page)).toBeVisible({ visible: !wide });
  });
}

test("the bottom bar is the sibling right after the banner and before the main region, and focus runs band, bar, then page", async ({
  page,
}) => {
  await openAt(page, "/games", PHONE);

  const order = await page.evaluate((selector) => {
    const header = document.querySelector("header");
    return [
      header?.nextElementSibling?.matches(selector),
      document.querySelector(selector)?.nextElementSibling?.localName,
    ];
  }, BAR);
  expect(order).toEqual([true, "main"]);

  await page.getByRole("link", { name: "Chess Coach" }).focus();
  const names: string[] = [];
  for (let step = 0; step < 6; step += 1) {
    await page.keyboard.press("Tab");
    names.push(
      await page.evaluate(
        () => (document.activeElement as HTMLElement).textContent ?? "",
      ),
    );
  }
  expect(names).toEqual([
    "Sign out",
    "Games",
    "Puzzles",
    "Weak spots",
    "Bots",
    "More",
  ]);
  await page.keyboard.press("Tab");
  await expect(page.locator("main :focus")).toHaveCount(1);
});

for (const width of [320, 1280]) {
  test(`a signed-out page keeps one Main navigation with the wordmark and Sign in, and no bottom bar, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/forgot-password");

    await expect(mainNav(page)).toHaveCount(1);
    await expect(
      page.getByRole("banner").getByRole("navigation", { name: "Main" }),
    ).toHaveCount(1);
    await expect(mainNav(page).getByRole("link")).toHaveText([
      "Chess Coach",
      "Sign in",
    ]);
    await expect(page.locator(BAR)).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^More/ })).toHaveCount(0);
  });
}

test.describe("More", () => {
  test.use({ viewport: PHONE });

  const panelLink = (page: Page, name: string) =>
    page.getByRole("link", { name, exact: true });

  async function openMore(page: Page, path = "/games") {
    await openAt(page, path, PHONE);
    await more(page).click();
    await expect(more(page)).toHaveAttribute("aria-expanded", "true");
  }

  test("its closed panel stays in the page, hidden, right after the button, and it has no menu role or popup", async ({
    page,
  }) => {
    await openAt(page, "/games", PHONE);

    const state = await more(page).evaluate((button) => {
      const panel = button.nextElementSibling as HTMLElement;
      return {
        controls: button.getAttribute("aria-controls") === panel.id,
        hidden: panel.hidden,
        shown: getComputedStyle(panel).display,
        haspopup: button.hasAttribute("aria-haspopup"),
        menus: panel.querySelectorAll("[role=menu], [role=menuitem]").length,
        links: panel.querySelectorAll("a").length,
      };
    });
    expect(state).toEqual({
      controls: true,
      hidden: true,
      shown: "none",
      haspopup: false,
      menus: 0,
      links: 2,
    });
    await expect(more(page)).toHaveAttribute("aria-expanded", "false");
    await expect(panelLink(page, "Settings")).toHaveCount(0);
  });

  test("a second press closes it", async ({ page }) => {
    await openMore(page);
    await expect(panelLink(page, "Repertoire")).toBeVisible();

    await more(page).click();

    await expect(more(page)).toHaveAttribute("aria-expanded", "false");
    await expect(panelLink(page, "Repertoire")).toHaveCount(0);
  });

  test("Escape closes it and returns focus to More when focus was inside", async ({
    page,
  }) => {
    await openMore(page);
    await panelLink(page, "Settings").focus();

    await page.keyboard.press("Escape");

    await expect(more(page)).toHaveAttribute("aria-expanded", "false");
    await expect(more(page)).toBeFocused();
  });

  test("Escape closes it without taking focus when focus was elsewhere", async ({
    page,
  }) => {
    await openMore(page);
    const signOut = page.getByRole("button", { name: "Sign out" });
    await page.evaluate(() => (document.activeElement as HTMLElement).blur());
    await signOut.focus();
    await expect(more(page)).toHaveAttribute("aria-expanded", "true");

    await page.keyboard.press("Escape");

    await expect(more(page)).toHaveAttribute("aria-expanded", "false");
    await expect(signOut).toBeFocused();
  });

  test("a click outside closes it and does not move focus off what was clicked", async ({
    page,
  }) => {
    await openMore(page);
    await more(page).focus();

    await heading(page).click();

    await expect(more(page)).toHaveAttribute("aria-expanded", "false");
    await expect(more(page)).not.toBeFocused();
  });

  test("tabbing out closes it without moving focus back, while tabbing inside keeps it open", async ({
    page,
  }) => {
    await openAt(page, "/games", PHONE);
    await more(page).focus();
    await page.keyboard.press("Enter");
    await expect(more(page)).toHaveAttribute("aria-expanded", "true");

    await page.keyboard.press("Tab");
    await expect(panelLink(page, "Repertoire")).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(panelLink(page, "Settings")).toBeFocused();
    await expect(more(page)).toHaveAttribute("aria-expanded", "true");

    await page.keyboard.press("Tab");

    await expect(more(page)).toHaveAttribute("aria-expanded", "false");
    await expect(more(page)).not.toBeFocused();
    await expect(page.locator("main").locator(":focus")).toHaveCount(1);
  });

  test("following a link closes it and goes to that page", async ({ page }) => {
    await openMore(page);

    await panelLink(page, "Settings").click();

    await expect(page).toHaveURL(/\/settings$/);
    await expect(more(page)).toHaveAttribute("aria-expanded", "false");
    await expect(panelLink(page, "Settings")).toHaveCount(0);
  });

  test("choosing the link of the page you are on closes it and focuses More", async ({
    page,
  }) => {
    await openMore(page, "/settings");

    await panelLink(page, "Settings").click();

    await expect(page).toHaveURL(/\/settings$/);
    await expect(more(page)).toHaveAttribute("aria-expanded", "false");
    await expect(more(page)).toBeFocused();
  });

  for (const [width, height] of [
    [320, 256],
    [320, 568],
    [568, 320],
  ] as const) {
    test(`its panel stays inside the viewport and above the bar, at ${width} by ${height}`, async ({
      page,
    }) => {
      await openAt(page, "/settings", { width, height });
      await more(page).click();

      const panel = await more(page).evaluate((button) => {
        const box = button.nextElementSibling!.getBoundingClientRect();
        return {
          left: box.left,
          right: box.right,
          top: box.top,
          bottom: box.bottom,
        };
      });
      const barBox = await bar(page).boundingBox();
      expect(panel.left).toBeGreaterThanOrEqual(0);
      expect(panel.right).toBeLessThanOrEqual(width);
      expect(panel.top).toBeGreaterThanOrEqual(0);
      expect(panel.bottom).toBeLessThanOrEqual(barBox!.y + 1);
    });
  }
});
