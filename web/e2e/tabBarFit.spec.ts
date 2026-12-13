import { expect, test, type Page } from "@playwright/test";
import { expectLittleShift } from "./layoutShift";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { ALL_EDGES, expectFocusRing } from "./ringProbe";
import { bar, BAR, LG, more, openAt, type Size } from "./tabBarPages";

const TARGET = 44;
const HEIGHT = 800;
const FONT_DELAY_MS = 600;
const PHONE_WIDTHS = [320, 375, 414, 568, 768, 1023];
const WIDE_WIDTHS = [1024, 1025, 1280, 1920];
const SIDEWAYS_WIDTHS = [320, 360, 375, 414, 568, 639, 640, 768, 1023, 1024];
const FACES = ["Onest", "fallback"] as const;
const VARIANTS = [
  { name: "plain", scale: 1, spacing: false },
  { name: "5% wider", scale: 1.05, spacing: false },
  { name: "text spacing", scale: 1, spacing: true },
  { name: "5% wider with text spacing", scale: 1.05, spacing: true },
] as const;

type Face = (typeof FACES)[number];

async function openFace(page: Page, face: Face, size: Size) {
  if (face === "fallback") await page.route("**/*.woff2", (r) => r.abort());
  await openAt(page, "/games", size);
  await page.waitForFunction(
    (wanted) =>
      [...document.fonts].some(
        (font) => /^"?Onest"?$/.test(font.family) && font.status === wanted,
      ),
    face === "fallback" ? "error" : "loaded",
  );
}

async function labelProblems(
  page: Page,
  { scale, spacing }: { scale: number; spacing: boolean },
) {
  return page.evaluate(
    ([selector, factor, spaced]) => {
      const nav = document.querySelector<HTMLElement>(selector as string)!;
      const tabs = [
        ...nav.querySelectorAll<HTMLElement>(
          ":scope > a, :scope > div > button",
        ),
      ];
      const problems: string[] = [];
      for (const tab of tabs) {
        const label = tab.querySelector<HTMLElement>("span.block")!;
        label.style.fontWeight = "700";
        const size = parseFloat(getComputedStyle(label).fontSize);
        label.style.fontSize = `${size * (factor as number)}px`;
        if (spaced) {
          label.style.letterSpacing = "0.12em";
          label.style.wordSpacing = "0.16em";
          label.style.lineHeight = "1.5";
        }
      }
      const widths = tabs.map((tab) => tab.getBoundingClientRect().width);
      if (Math.max(...widths) - Math.min(...widths) > 1) {
        problems.push(`tab widths differ: ${widths.join(", ")}`);
      }
      for (const tab of tabs) {
        const label = tab.querySelector<HTMLElement>("span.block")!;
        const name = label.textContent;
        const box = tab.getBoundingClientRect();
        const range = document.createRange();
        range.selectNodeContents(label);
        const lines = [...range.getClientRects()];
        const text = {
          left: Math.min(...lines.map((line) => line.left)),
          right: Math.max(...lines.map((line) => line.right)),
          top: Math.min(...lines.map((line) => line.top)),
          bottom: Math.max(...lines.map((line) => line.bottom)),
        };
        if (text.left < box.left - 0.01 || text.right > box.right + 0.01) {
          problems.push(
            `${name}: text ${text.left}-${text.right} passes tab ${box.left}-${box.right}`,
          );
        }
        if (text.top < box.top || text.bottom > box.bottom) {
          problems.push(`${name}: text passes the tab vertically`);
        }
        if (tab.scrollWidth > tab.clientWidth) {
          problems.push(`${name}: tab scrolls sideways`);
        }
        const words = (name ?? "").split(" ").length;
        if (lines.length > words) problems.push(`${name}: a word is broken`);
        const style = getComputedStyle(label);
        const tabStyle = getComputedStyle(tab);
        const rem = parseFloat(
          getComputedStyle(document.documentElement).fontSize,
        );
        if (
          Math.abs(label.getBoundingClientRect().height - 2.25 * rem) > 0.01
        ) {
          problems.push(`${name}: the label box is not 2.25rem tall`);
        }
        for (const [what, value] of [
          ["hyphens", style.hyphens === "none"],
          ["overflow-wrap", style.overflowWrap === "normal"],
          ["word-break", style.wordBreak === "normal"],
          ["text-overflow", style.textOverflow === "clip"],
          ["label overflow", style.overflow === "visible"],
          ["tab overflow", tabStyle.overflow === "visible"],
          ["padding", parseFloat(tabStyle.paddingLeft) <= 0.25 * rem],
          ["padding", parseFloat(tabStyle.paddingRight) <= 0.25 * rem],
        ] as const) {
          if (!value) problems.push(`${name}: ${what}`);
        }
      }
      return problems;
    },
    [BAR, scale, spacing] as const,
  );
}

for (const width of PHONE_WIDTHS) {
  for (const face of FACES) {
    test(`no tab label passes its tab and the five tabs are as wide as each other with ${face}, wider text and text spacing, at ${width} pixels`, async ({
      page,
    }) => {
      await openFace(page, face, { width, height: HEIGHT });

      for (const variant of VARIANTS) {
        expect(await labelProblems(page, variant), variant.name).toEqual([]);
        await page.reload();
        await expect(bar(page)).toBeVisible();
        await page.waitForFunction(() => document.fonts.status === "loaded");
      }
    });
  }
}

async function bandProblems(page: Page, scale: number) {
  return page.evaluate((factor) => {
    const band = document.querySelector("header")!;
    for (const control of band.querySelectorAll<HTMLElement>("a, button")) {
      if (control.getClientRects().length === 0) continue;
      const size = parseFloat(getComputedStyle(control).fontSize);
      control.style.fontSize = `${size * factor}px`;
    }
    const shown = [...band.querySelectorAll<HTMLElement>("a, button")].filter(
      (control) => control.getClientRects().length > 0,
    );
    const centres = shown.map((control) => {
      const box = control.getBoundingClientRect();
      return box.top + box.height / 2;
    });
    const problems: string[] = [];
    if (shown.length !== 8) problems.push(`${shown.length} controls show`);
    if (Math.max(...centres) - Math.min(...centres) > 1) {
      problems.push(`the band wraps: ${centres.join(", ")}`);
    }
    for (const control of shown) {
      if (control.getBoundingClientRect().height > 56) {
        problems.push(`${control.textContent} is tall`);
      }
    }
    return problems;
  }, scale);
}

for (const width of WIDE_WIDTHS) {
  for (const face of FACES) {
    test(`the top band holds the wordmark, six links and Sign out in one row with ${face} and with text 5% wider, at ${width} pixels`, async ({
      page,
    }) => {
      await openFace(page, face, { width, height: HEIGHT });

      expect(await bandProblems(page, 1)).toEqual([]);
      expect(await bandProblems(page, 1.05)).toEqual([]);
      await expect(bar(page)).toBeHidden();
    });
  }
}

for (const face of FACES) {
  test(`the breakpoint is 1024 pixels with ${face}: one pixel below it shows the bottom bar and the band's two controls, and at it the six links`, async ({
    page,
  }) => {
    await openFace(page, face, { width: LG - 1, height: HEIGHT });

    await expect(bar(page)).toBeVisible();
    await expect(
      page.getByRole("banner").locator("a, button").filter({ visible: true }),
    ).toHaveCount(2);

    await page.setViewportSize({ width: LG, height: HEIGHT });

    await expect(bar(page)).toBeHidden();
    await expect(
      page.getByRole("banner").locator("a, button").filter({ visible: true }),
    ).toHaveCount(8);
  });
}

test("the band's inner frame is the DESIGN.md wrap on every page, and each page keeps its own width inside it", async ({
  page,
}) => {
  const frames: Record<string, number[]> = {};
  for (const [path, width] of [
    ["/games", 639],
    ["/games", 1023],
    ["/games", LG],
    ["/games", 1280],
    ["/games", 1440],
    ["/settings", 639],
    ["/settings", LG],
    ["/settings", 1280],
    ["/settings", 1440],
  ] as const) {
    await openAt(page, path, { width, height: HEIGHT });
    const frame = await page.evaluate(() => {
      const inner = document.querySelector("header")!.firstElementChild!;
      const box = inner.getBoundingClientRect();
      const main = document.querySelector("main")!.getBoundingClientRect();
      return [box.width, box.x, main.width];
    });
    frames[`${path} ${width}`] = frame;
  }

  expect(frames["/games 639"]).toEqual([591, 24, 591]);
  expect(frames["/games 1023"]).toEqual([927, 48, 927]);
  expect(frames["/games 1024"]).toEqual([864, 80, 864]);
  expect(frames["/games 1280"]).toEqual([1120, 80, 1120]);
  expect(frames["/games 1440"]).toEqual([1280, 80, 1280]);
  expect(frames["/settings 639"]).toEqual([591, 24, 591]);
  expect(frames["/settings 1024"]).toEqual([864, 80, 624]);
  expect(frames["/settings 1280"]).toEqual([1120, 80, 624]);
  expect(frames["/settings 1440"]).toEqual([1280, 80, 624]);
});

for (const width of [...PHONE_WIDTHS, ...WIDE_WIDTHS]) {
  test(`every tab, link in More and Sign out is 44 pixels tall and wide at least, at ${width} pixels`, async ({
    page,
  }) => {
    await openAt(page, "/games", { width, height: HEIGHT });
    if (width < LG) await more(page).click();

    const targets = page
      .locator(`header, ${BAR}`)
      .locator("a, button")
      .filter({ visible: true });
    const boxes = await targets.evaluateAll((nodes) =>
      nodes.map((node) => {
        const box = node.getBoundingClientRect();
        return [node.textContent, box.width, box.height] as const;
      }),
    );
    expect(boxes.length).toBeGreaterThanOrEqual(width < LG ? 9 : 8);
    for (const [name, wide, tall] of boxes) {
      expect(tall, `${name} height`).toBeGreaterThanOrEqual(TARGET);
      expect(wide, `${name} width`).toBeGreaterThanOrEqual(TARGET);
    }
  });
}

test("every tab and every link in More shows a ring on all four sides, at 320 pixels", async ({
  page,
}) => {
  await openAt(page, "/games", { width: 320, height: 568 });

  const tabs = bar(page).locator(":scope > a, :scope > div > button");
  await expect(tabs).toHaveCount(5);
  for (const tab of await tabs.all()) {
    await expectFocusRing(page, tab, ALL_EDGES);
  }
  await more(page).click();
  for (const name of ["Repertoire", "Settings"]) {
    await expectFocusRing(
      page,
      bar(page).getByRole("link", { name }),
      ALL_EDGES,
    );
  }
});

test("the current tab is marked by ink text and a 2 pixel ink bar just above the middle of it, and no other tab has either", async ({
  page,
}) => {
  await openAt(page, "/puzzles", { width: 375, height: 667 });

  const looks = await bar(page).evaluate((nav) => {
    const current = nav.querySelector("[aria-current=page]")!;
    const other = nav.querySelector("a:not([aria-current])")!;
    const mark = current.querySelector("[data-current-bar]")!;
    const tab = current.getBoundingClientRect();
    const line = mark.getBoundingClientRect();
    return {
      text: current.textContent,
      marks: nav.querySelectorAll("[data-current-bar]").length,
      ink: getComputedStyle(current).color,
      muted: getComputedStyle(other).color,
      line: getComputedStyle(mark).backgroundColor,
      height: line.height,
      gap: line.top - tab.top,
      left: (line.left - tab.left) / tab.width,
      right: (tab.right - line.right) / tab.width,
      otherMarks: other.querySelectorAll("[data-current-bar]").length,
    };
  });

  expect(looks.text).toBe("Puzzles");
  expect(looks.marks).toBe(1);
  expect(looks.otherMarks).toBe(0);
  expect(looks.line).toBe(looks.ink);
  expect(looks.muted).not.toBe(looks.ink);
  expect(looks.height).toBe(2);
  expect(looks.gap).toBeCloseTo(-4, 1);
  expect(looks.left).toBeCloseTo(0.22, 2);
  expect(looks.right).toBeCloseTo(0.22, 2);
});

for (const width of [320, 375]) {
  test(`the bar's 12 pixel labels, the open More panel and the band are readable, at ${width} pixels`, async ({
    page,
  }) => {
    await openAt(page, "/settings", { width, height: 667 });
    await more(page).click();

    const size = await bar(page).evaluate(
      (nav) => getComputedStyle(nav.querySelector("span.block")!).fontSize,
    );
    expect(size).toBe("12px");
    await expectReadable(bar(page));
    await expectReadable(page.getByRole("banner"));
  });
}

for (const [width, height] of [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const) {
  test(`the page moves by 0.1 at most when its font arrives after the first paint, at ${width} pixels`, async ({
    page,
  }) => {
    await page.route("**/*.woff2", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, FONT_DELAY_MS));
      await route.fallback();
    });
    await openAt(page, "/games", { width, height });
    await page.waitForFunction(() =>
      [...document.fonts].some(
        (font) => /^"?Onest"?$/.test(font.family) && font.status === "loaded",
      ),
    );

    await expectLittleShift(page);
  });
}

for (const width of SIDEWAYS_WIDTHS) {
  test(`neither the page nor the bars scroll sideways at ${width} pixels, with More open`, async ({
    page,
  }) => {
    await openAt(page, "/games", { width, height: 667 });
    if (width < LG) await more(page).click();

    const fits = await page.evaluate(() => ({
      page: document.documentElement.scrollWidth <= window.innerWidth,
      shown: [
        ...document.querySelectorAll(
          "header a, header button, nav[data-tab-bar] a, nav[data-tab-bar] button, nav[data-tab-bar] div",
        ),
      ]
        .filter((control) => control.getClientRects().length > 0)
        .every((control) => {
          const box = control.getBoundingClientRect();
          return box.left >= 0 && box.right <= window.innerWidth;
        }),
    }));
    expect(fits).toEqual({ page: true, shown: true });
  });
}

test("the bars load and More opens under the Content Security Policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await openAt(page, "/games", { width: 375, height: 667 });

  await more(page).click();
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await expect(page).toHaveURL(/\/settings$/);
  await page.setViewportSize({ width: 1280, height: 800 });

  await expectNoViolations(page, violations);
});

test("the viewport covers the screen and still allows zooming", async ({
  page,
}) => {
  await openAt(page, "/games", { width: 375, height: 667 });

  const content = await page
    .locator('meta[name="viewport"]')
    .getAttribute("content");
  expect(content).toBe(
    "width=device-width, initial-scale=1.0, viewport-fit=cover",
  );
});
