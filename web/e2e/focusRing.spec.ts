import { expect, test, type Locator, type Page } from "@playwright/test";
import game from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const MIN_CONTRAST = 3;
const MIN_WIDTH = 2;
const NEIGHBOURS = 2;
const REACH = 14;
const DEPTH = 6;
const ALL_EDGES = ["left", "right", "top", "bottom"] as const;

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
  const right = Math.ceil(box.x + box.width);
  const bottom = Math.ceil(box.y + box.height);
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

async function expectFocusRing(
  page: Page,
  target: Locator,
  edges: readonly Edge[] = ["left"],
) {
  await target.scrollIntoViewIfNeeded();
  const box = await target.boundingBox();
  const view = page.viewportSize();
  if (!box || !view) throw new Error("the button has no size");
  const strips = edges.map((edge) => ({ edge, ...stripAt(edge, box, view) }));
  const before = [];
  for (const strip of strips) before.push(await readEdge(page, strip));

  await target.focus();
  await page.keyboard.press("Shift");
  expect(await target.evaluate((el) => el.matches(":focus-visible"))).toBe(
    true,
  );
  for (const [i, strip] of strips.entries()) {
    expectRing(strip.edge, before[i], await readEdge(page, strip));
  }
}

test("a keyboard-focused default button shows a ring apart from its fill", async ({
  page,
}) => {
  await page.goto("/sign-in");

  await expectFocusRing(page, page.getByRole("button", { name: "Sign in" }));
});

test("a keyboard-focused destructive button shows a ring apart from its fill", async ({
  page,
}) => {
  await answerApi(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/settings");

  await expectFocusRing(
    page,
    page.getByRole("button", { name: "Delete my account" }),
  );
});

test("the keyboard-focused current move shows a ring apart from its fill", async ({
  page,
}) => {
  await answerApi(page, { [`GET /games/${game.id}`]: { data: game } });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(`/games/${game.id}`);

  await expectFocusRing(page, page.locator("button[aria-current='true']"));
});

const PAGE_WIDTHS = [375, 1280];

const mainControls = (page: Page) =>
  page.getByRole("main").locator("a, button:enabled, input, select");

const dialogControls = (page: Page) =>
  page.getByRole("dialog").locator("button:enabled, input");

async function expectEveryRing(page: Page, controls: Locator, count: number) {
  await expect(controls).toHaveCount(count);
  for (const control of await controls.all()) {
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => (document.activeElement as HTMLElement).blur());
    await control.evaluate((el) => el.scrollIntoView({ block: "center" }));
    await expectFocusRing(page, control, ALL_EDGES);
  }
}

const savedAccount = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: "2026-12-08T10:00:00Z",
};
const savedGoal = {
  site: "chesscom",
  time_class: "rapid",
  current_rating: 850,
  goal_rating: 1000,
};
const unknownUsernameSync = {
  id: "00000000-0000-4000-8000-0000000000ab",
  site: "chesscom",
  status: "failed",
  imported_count: 0,
  skipped_count: 0,
  error_code: "unknown_username",
};

async function signInWith(
  page: Page,
  answers: Parameters<typeof answerApi>[1],
) {
  await answerApi(page, answers);
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
}

for (const width of PAGE_WIDTHS) {
  for (const [name, path, count] of [
    ["sign-in", "/sign-in", 5],
    ["sign-up", "/sign-up", 4],
    ["forgot-password", "/forgot-password", 3],
    ["not-found", "/nowhere", 1],
    ["email confirmation", "/auth/callback#type=signup&token_hash=x", 1],
    ["password reset link", "/auth/callback#type=recovery&token_hash=x", 1],
    ["used link", "/auth/callback", 1],
  ] as const) {
    test(`every keyboard-focused control on the ${name} page shows a ring on all four sides, at ${width} pixels`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.goto(path);

      await expectEveryRing(page, mainControls(page), count);
    });
  }

  test(`every keyboard-focused control on the reset-password page shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await signInWith(page, {});
    await page.goto("/reset-password");

    await expectEveryRing(page, mainControls(page), 3);
  });

  test(`every keyboard-focused control on the welcome page shows a ring on all four sides, in both steps, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    let linked: unknown[] = [];
    await signInWith(page, {
      "GET /chess-accounts": () => ({ data: linked }),
      "GET /goals": { data: [] },
      "GET /syncs/latest": { data: unknownUsernameSync },
      "GET /games": { data: [], meta: { limit: 20, next_cursor: null } },
    });
    await page.goto("/welcome");
    await expectEveryRing(page, mainControls(page), 5);

    linked = [savedAccount];
    await page.reload();
    await expect(
      page.getByRole("heading", { name: "Step 2 of 2: Set a goal" }),
    ).toBeVisible();
    await expectEveryRing(page, mainControls(page), 6);
  });

  test(`every keyboard-focused control and dialog button on the settings page shows a ring on all four sides, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await signInWith(page, {
      "GET /chess-accounts": { data: [savedAccount] },
      "GET /goals": { data: [savedGoal] },
    });
    await page.goto("/settings");
    await expect(page.getByText("chess.com Rapid: 850 to 1000")).toBeVisible();
    await expectEveryRing(page, mainControls(page), 13);

    await page.getByRole("button", { name: "Unlink chess.com" }).click();
    await expectEveryRing(page, dialogControls(page), 2);
    await page.keyboard.press("Escape");

    await page.getByRole("button", { name: "Delete my account" }).click();
    await page.getByLabel("Type DELETE to confirm").fill("DELETE");
    await expectEveryRing(page, dialogControls(page), 3);
  });
}

function shellControls(page: Page) {
  return page
    .getByRole("banner")
    .or(page.getByRole("contentinfo"))
    .locator("a, button");
}

const SHELL_WIDTHS = [320, 375, 639, 640, 1280, 1920];

for (const width of SHELL_WIDTHS) {
  test(`every keyboard-focused link and button in the top bar and footer shows a ring on all four sides, signed in at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await answerApi(page, {
      "GET /chess-accounts": { data: [] },
      "GET /goals": { data: [] },
    });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/settings");

    const controls = shellControls(page);
    await expect(controls).toHaveCount(5);
    for (const control of await controls.all()) {
      await expectFocusRing(page, control, ALL_EDGES);
    }
  });
}

for (const width of [320, 1280]) {
  test(`the top bar's Sign in link shows a ring on all four sides when signed out, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/sign-in");

    const controls = shellControls(page);
    await expect(controls).toHaveCount(2);
    for (const control of await controls.all()) {
      await expectFocusRing(page, control, ALL_EDGES);
    }
  });
}
