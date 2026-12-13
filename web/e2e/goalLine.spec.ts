import {
  expect,
  test,
  type BrowserContext,
  type Locator,
  type Page,
} from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { GOALS, LONGEST_FIRST } from "./goalLineData";
import { siteNames, timeClassLabel, type Site } from "../src/lib/vocab.ts";
import { answerAuth, seed, signInAs } from "./signedIn";
import { answerWeaknesses, weaknesses } from "./weaknessesData";

const NOW = new Date("2026-12-10T10:00:30Z");
const FIRST_WIDTH = 320;
const LAST_WIDTH = 1023;
const HEIGHT = 800;
const SAME_SPOT_PX = 0.5;
const ONE_LINE_FROM_PX = 480;
const BORDER_PX = 3;
const PADDING_PX = 24;
const HEADER_PX = 44;
const TWO_LINES_PX = 52;
const RULE_PX = 1;
const ONE_LINE_PX = 36;
const TEXT_SCALES = [0.95, 1.05];
const GAMES_CARD_FRAME_PX = 2 + 48 + 44 + 12;
const GAMES_PAGE_INSET_PX = 98;
const ROW_OF_THREE_FROM_PX = 928;
const ROW_OF_THREE_INSET_PX = 96;
const CARD_INSET_PX = 50;
const GAMES_NO_GOAL_PX = 24 + 12 + 44;
const GAMES_ROW_PX = { one: 44, two: 64 };
const LONG_NAME_CHARS = 18;
const STACKS_BELOW_PX = { short: 280, long: 336 };
const SCALE_WIDTHS = [320, 377, 378, 433, 434, 639, 640, 927, 928, 1023];
const SPACING_WIDTHS = [320, 378, 434, 640, 928, 1023];
const SCROLL_WIDTHS = [320, 360, 479, 480, 640, 720, 1280, 1920];
const goalsIn = (n: number) => `${n} goal${n === 1 ? "" : "s"}`;
const widths = Array.from(
  { length: LAST_WIDTH - FIRST_WIDTH + 1 },
  (_, n) => FIRST_WIDTH + n,
);

const IMPORT_LINE = {
  id: "00000000-0000-4000-8000-0000000000aa",
  site: "chesscom",
  status: "done",
  imported_count: 100,
  skipped_count: 6,
  error_code: null,
};

type Goal = (typeof GOALS)[number];
type Surface = "games" | "weaknesses";
type Fonts = "blocked" | "loaded";
type Setup = { surface: Surface; goals: Goal[]; imported?: boolean };
type Place = { y: number; height: number };
type Change =
  { kind: "scale"; factor: number } | { kind: "spacing" } | { kind: "none" };
type Report = { top: number; height: number; passing: string[] };

function heightOf(width: number, count: number) {
  const rows =
    width < ONE_LINE_FROM_PX
      ? count * TWO_LINES_PX + Math.max(count - 1, 0) * RULE_PX
      : count * ONE_LINE_PX;
  return BORDER_PX + PADDING_PX + HEADER_PX + rows;
}

async function open(
  page: Page,
  { surface, goals, imported = false }: Setup,
  fonts: Fonts,
) {
  await page.clock.setFixedTime(NOW);
  if (fonts === "blocked") await page.route("**/*.woff2", (r) => r.abort());
  if (surface === "games") {
    await answerApi(page, {
      "GET /chess-accounts": {
        data: [
          {
            site: "chesscom",
            username: "rook_roller",
            last_synced_at: "2026-12-08T10:00:00Z",
          },
        ],
      },
      "GET /goals": { data: goals },
      "GET /syncs/latest": { data: imported ? IMPORT_LINE : null },
      "GET /games": { data: [], meta: gamesMeta() },
    });
  } else {
    await answerWeaknesses(page, { ...weaknesses, goals });
  }
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.setViewportSize({ width: FIRST_WIDTH, height: HEIGHT });
  await page.goto(`/${surface}`);
  const strip =
    surface === "games"
      ? page.getByRole("region", { name: "Review goals" })
      : page.locator("main .border-spot");
  await expect(strip.getByRole("link")).toBeVisible();
  await page.waitForFunction(
    (wanted) =>
      [...document.fonts].some(
        (face) => /^"?Onest"?$/.test(face.family) && face.status === wanted,
      ),
    fonts === "blocked" ? "error" : "loaded",
  );
  return strip;
}

async function openBoth(page: Page, context: BrowserContext, setup: Setup) {
  const onestPage = await context.newPage();
  const strips = await Promise.all([
    open(page, setup, "blocked"),
    open(onestPage, setup, "loaded"),
  ]);
  return { pages: [page, onestPage], strips };
}

function placeOf(strip: Locator, belowTheElementAbove: boolean) {
  return strip.evaluate((node, relative) => {
    const { top, height } = node.getBoundingClientRect();
    const above = node.previousElementSibling?.getBoundingClientRect();
    return { y: relative && above ? top - above.bottom : top, height };
  }, belowTheElementAbove);
}

function faceDrift([fallback, onest]: Place[], width: number) {
  return (["y", "height"] as const)
    .filter((key) => Math.abs(fallback[key] - onest[key]) > SAME_SPOT_PX)
    .map(
      (key) =>
        `${width} px: ${key} ${fallback[key]} with the fallback font vs ${onest[key]} with Onest`,
    );
}

function gamesCardHeight(width: number, goals: Goal[]) {
  if (goals.length === 0) {
    return GAMES_CARD_FRAME_PX + GAMES_NO_GOAL_PX;
  }
  const inner =
    width >= ROW_OF_THREE_FROM_PX
      ? (width - ROW_OF_THREE_INSET_PX) / 3 - CARD_INSET_PX
      : width - GAMES_PAGE_INSET_PX;
  const rows = goals.map((goal) => {
    const name = `${siteNames[goal.site as Site]} ${timeClassLabel(goal.site as Site, goal.time_class as never)}`;
    const limit =
      STACKS_BELOW_PX[name.length > LONG_NAME_CHARS ? "long" : "short"];
    return inner < limit ? GAMES_ROW_PX.two : GAMES_ROW_PX.one;
  });
  return GAMES_CARD_FRAME_PX + rows.reduce((sum, row) => sum + row, 0);
}

function expectedHeight(surface: Surface, width: number, goals: Goal[]) {
  return surface === "games"
    ? gamesCardHeight(width, goals)
    : heightOf(width, goals.length);
}

function formulaDrift(boxes: Place[], width: number, expected: number) {
  return boxes
    .filter(({ height }) => Math.abs(height - expected) > 0.5)
    .map(
      ({ height }) => `${width} px: height ${height} vs ${expected} expected`,
    );
}

async function driftsAt(
  { pages, strips }: Awaited<ReturnType<typeof openBoth>>,
  at: number[],
  setup: Pick<Setup, "surface" | "goals">,
  belowTheElementAbove = false,
) {
  const faceDrifts: string[] = [];
  const formula: string[] = [];
  for (const width of at) {
    await Promise.all(
      pages.map((p) => p.setViewportSize({ width, height: HEIGHT })),
    );
    const boxes = await Promise.all(
      strips.map((strip) => placeOf(strip, belowTheElementAbove)),
    );
    faceDrifts.push(...faceDrift(boxes, width));
    formula.push(
      ...formulaDrift(
        boxes,
        width,
        expectedHeight(setup.surface, width, setup.goals),
      ),
    );
  }
  return { faceDrifts, formula };
}

const sweeps = [false, true].flatMap((imported) =>
  [0, 1, 2, 3, 10].map((count) => ({ imported, count })),
);

for (const { imported, count } of sweeps) {
  test(`the goal strip of ${goalsIn(count)}${imported ? " under an import line" : ""} is as high and as tall with the fallback font as with Onest, at every width from ${FIRST_WIDTH} to ${LAST_WIDTH} pixels`, async ({
    page,
    context,
  }) => {
    const setup = {
      surface: "games",
      goals: LONGEST_FIRST.slice(0, count),
      imported,
    } as const;
    const both = await openBoth(page, context, setup);

    const { faceDrifts, formula } = await driftsAt(both, widths, setup);
    expect(faceDrifts).toEqual([]);
    expect(formula).toEqual([]);
  });
}

const pick = (...at: number[]) => at.map((n) => LONGEST_FIRST[n]);

const pins: [Surface, number, Goal[]][] = [
  ["games", 377, GOALS.slice(0, 3)],
  ["games", 378, GOALS.slice(0, 3)],
  ["games", 433, GOALS.slice(0, 3)],
  ["games", 434, GOALS.slice(0, 3)],
  ["games", 639, GOALS.slice(1, 3)],
  ["games", 640, GOALS.slice(0, 3)],
  ["games", 927, GOALS.slice(0, 3)],
  ["games", 928, GOALS.slice(0, 3)],
  ["games", 1023, GOALS.slice(0, 3)],
  ["weaknesses", 320, pick(0, 1)],
  ["weaknesses", 479, pick(5, 2, 3)],
  ["weaknesses", 480, pick(8, 9, 3, 1, 4, 2, 0, 7, 6)],
];

for (const [surface, width, goals] of pins) {
  test(`the goal strip of ${goalsIn(goals.length)} on the ${surface} page is as high and as tall with the fallback font as with Onest, at ${width} pixels`, async ({
    page,
    context,
  }) => {
    const both = await openBoth(page, context, { surface, goals });

    const { faceDrifts, formula } = await driftsAt(both, [width], {
      surface,
      goals,
    });
    expect(faceDrifts).toEqual([]);
    expect(formula).toEqual([]);
  });
}

function measure(strip: Locator, change: Change): Promise<Report> {
  return strip.evaluate((node, how) => {
    const touched = [
      "font-size",
      "letter-spacing",
      "word-spacing",
      "line-height",
      "margin-bottom",
    ];
    const all = [node, ...node.querySelectorAll("*")] as HTMLElement[];
    const sizes = all.map((el) => parseFloat(getComputedStyle(el).fontSize));
    all.forEach((el, n) => {
      if (how.kind === "scale") {
        el.style.fontSize = `${sizes[n] * how.factor}px`;
      }
      if (how.kind === "spacing") {
        const put = (name: string, value: string) =>
          el.style.setProperty(name, value, "important");
        put("letter-spacing", `${sizes[n] * 0.12}px`);
        put("word-spacing", `${sizes[n] * 0.16}px`);
        put("line-height", "1.5");
        if (el.tagName === "P") put("margin-bottom", `${sizes[n] * 2}px`);
      }
    });
    const box = node.getBoundingClientRect();
    const style = getComputedStyle(node);
    const right =
      box.right -
      parseFloat(style.paddingRight) -
      parseFloat(style.borderRightWidth);
    const passing: string[] = [];
    for (const el of all) {
      const writes = [...el.childNodes].some(
        (child) =>
          child.nodeType === Node.TEXT_NODE && child.textContent?.trim(),
      );
      if (!writes || el.closest(".sr-only")) continue;
      const range = document.createRange();
      range.selectNodeContents(el);
      const text = range.getBoundingClientRect();
      const name = el.textContent?.trim();
      if (text.right > right + 0.5) {
        passing.push(`"${name}" ends ${text.right - right} px past the strip`);
      }
      if (text.top < box.top - 0.5 || text.bottom > box.bottom + 0.5) {
        passing.push(`"${name}" leaves the strip above or below`);
      }
    }
    all.forEach((el) =>
      touched.forEach((name) => el.style.removeProperty(name)),
    );
    return { top: box.top, height: box.height, passing };
  }, change);
}

const fontRuns: [string, Fonts][] = [
  ["the fallback font", "blocked"],
  ["Onest", "loaded"],
];

for (const [name, fonts] of fontRuns) {
  test(`the goal strip of ten goals keeps its place and its text inside when the text is 5% smaller or larger, with ${name}, at 320, 377, 378, 433, 434, 639, 640, 927, 928 and 1023 pixels`, async ({
    page,
  }) => {
    const strip = await open(
      page,
      { surface: "games", goals: LONGEST_FIRST },
      fonts,
    );

    const problems: string[] = [];
    for (const width of SCALE_WIDTHS) {
      await page.setViewportSize({ width, height: HEIGHT });
      const before = await measure(strip, { kind: "none" });
      for (const factor of TEXT_SCALES) {
        const after = await measure(strip, { kind: "scale", factor });
        if (
          Math.abs(after.top - before.top) > SAME_SPOT_PX ||
          Math.abs(after.height - before.height) > SAME_SPOT_PX
        ) {
          problems.push(
            `${width} px at ${factor}: ${before.top}, ${before.height} became ${after.top}, ${after.height}`,
          );
        }
        problems.push(
          ...after.passing.map((p) => `${width} px at ${factor}: ${p}`),
        );
      }
    }
    expect(problems).toEqual([]);
  });

  test(`the goal strip of ten goals keeps its place and its text inside under WCAG text spacing, with ${name}, at 320, 378, 434, 640, 928 and 1023 pixels`, async ({
    page,
  }) => {
    const strip = await open(
      page,
      { surface: "games", goals: LONGEST_FIRST },
      fonts,
    );

    const problems: string[] = [];
    for (const width of SPACING_WIDTHS) {
      await page.setViewportSize({ width, height: HEIGHT });
      const before = await measure(strip, { kind: "none" });
      const after = await measure(strip, { kind: "spacing" });
      if (
        Math.abs(after.top - before.top) > SAME_SPOT_PX ||
        Math.abs(after.height - before.height) > SAME_SPOT_PX
      ) {
        problems.push(
          `${width} px: ${before.top}, ${before.height} became ${after.top}, ${after.height}`,
        );
      }
      problems.push(...after.passing.map((p) => `${width} px: ${p}`));
    }
    expect(problems).toEqual([]);
  });
}

test("the text check notices text that is too wide for the strip", async ({
  page,
}) => {
  const strip = await open(
    page,
    { surface: "games", goals: LONGEST_FIRST },
    "loaded",
  );

  const { passing } = await measure(strip, { kind: "scale", factor: 3 });

  expect(passing.length).toBeGreaterThan(0);
});

for (const surface of ["games", "weaknesses"] as const) {
  test(`the ${surface} page with ten goals has no sideways scroll from ${FIRST_WIDTH} to 1920 pixels`, async ({
    page,
  }) => {
    await open(page, { surface, goals: LONGEST_FIRST }, "loaded");

    const wide: number[] = [];
    for (const width of SCROLL_WIDTHS) {
      await page.setViewportSize({ width, height: HEIGHT });
      const fits = await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      );
      if (!fits) wide.push(width);
    }
    expect(wide).toEqual([]);
  });
}

for (const surface of ["games", "weaknesses"] as const) {
  test(`the goals of the ${surface} page are a list named by its label, one item for each goal`, async ({
    page,
  }) => {
    const strip = await open(
      page,
      { surface, goals: GOALS.slice(0, 3) },
      "loaded",
    );

    const list = strip.getByRole("list", {
      name: surface === "games" ? "Review goals" : "Goals",
    });
    await expect(list.getByRole("listitem")).toHaveText(
      [
        ["chess.com Rapid", "850 to 1000"],
        ["Lichess Blitz", "900 to 1100"],
        ["Lichess Correspondence", "1200 to 1400"],
      ].map(([name, figure]) =>
        surface === "games"
          ? new RegExp(`^${name}\\s*${figure}`)
          : `${name} ${figure}`,
      ),
    );
  });
}
