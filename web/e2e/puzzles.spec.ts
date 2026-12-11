import { expect, test, type Page } from "@playwright/test";
import { expectLittleShift } from "./layoutShift";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { ALL_EDGES, expectFocusRing } from "./ringProbe";
import {
  aBatch,
  aBlackPuzzle,
  answer,
  aPuzzle,
  attemptBodies,
  notChecked,
  openPuzzles,
  revealed,
  showFirstPuzzle,
  solved,
  wrong,
} from "./puzzlesData";

const TARGET = 44;
const MIN_SQUARE = 32;
const SLOW_ANSWER_MS = 300;
const FONT_DELAY_MS = 600;
const WIDTHS = [320, 360, 375, 414, 639, 640, 768, 1024, 1280, 1920];
const NEXT_DUE = "2026-12-12T12:00:00Z";

const yourMove = (page: Page) =>
  page.getByRole("combobox", { name: "Your move" });
const theAnswer = (page: Page) =>
  page.getByRole("heading", { level: 3, name: "The answer" });

async function play(page: Page, move: string) {
  await yourMove(page).selectOption(move);
  await page.getByRole("button", { name: "Play" }).click();
}

const states: [string, (page: Page, width: number) => Promise<void>][] = [
  [
    "a puzzle",
    async (page, width) => {
      await openPuzzles(page, { width });
      await showFirstPuzzle(page);
    },
  ],
  [
    "a puzzle with both hints and a wrong move",
    async (page, width) => {
      await openPuzzles(page, { width, attempt: { data: wrong } });
      await showFirstPuzzle(page);
      await page.getByRole("button", { name: "Hint: what went wrong" }).click();
      await page.getByRole("button", { name: "Hint: which piece" }).click();
      await play(page, "f3e5");
      await expect(page.getByText(/^Not quite\./)).toBeVisible();
    },
  ],
  [
    "a puzzle whose move could not be checked",
    async (page, width) => {
      await openPuzzles(page, {
        width,
        attempt: { data: notChecked("busy") },
      });
      await showFirstPuzzle(page);
      await play(page, "d2d3");
      await expect(page.getByText(/wasn't counted as wrong/)).toBeVisible();
    },
  ],
  [
    "the answer",
    async (page, width) => {
      await openPuzzles(page, {
        width,
        attempt: {
          data: {
            ...solved,
            answer: {
              ...answer,
              explanation: `${answer.explanation} ${answer.explanation} ${answer.explanation}`,
            },
          },
        },
      });
      await showFirstPuzzle(page);
      await play(page, "d2d3");
      await expect(theAnswer(page)).toBeVisible();
    },
  ],
  [
    "the daily check limit",
    async (page, width) => {
      await openPuzzles(page, {
        width,
        attempt: {
          status: 429,
          data: null,
          error: "daily_puzzle_check_limit",
          headers: { "retry-after": "3600" },
        },
      });
      await showFirstPuzzle(page);
      await play(page, "d2d3");
      await expect(page.getByRole("alert")).toContainText(
        "today's limit of 100 move checks",
      );
    },
  ],
  [
    "no reviewed games",
    async (page, width) => {
      await openPuzzles(page, {
        width,
        batches: [aBatch([], { games: 0, new: 0 })],
      });
      await expect(page.getByText("No reviewed games yet")).toBeVisible();
    },
  ],
  [
    "nothing flagged at the goal",
    async (page, width) => {
      await openPuzzles(page, { width, batches: [aBatch([], { new: 0 })] });
      await expect(page.getByText("No puzzles yet")).toBeVisible();
    },
  ],
  [
    "everything done for now",
    async (page, width) => {
      await openPuzzles(page, {
        width,
        batches: [aBatch([], { new: 0, next_due_at: NEXT_DUE })],
      });
      await expect(page.getByText("You're done for now")).toBeVisible();
    },
  ],
  [
    "a read limit",
    async (page, width) => {
      await openPuzzles(page, {
        width,
        extra: {
          "GET /puzzles": { status: 429, data: null, error: "rate_limited" },
        },
      });
      await expect(page.getByRole("alert")).toContainText("too often");
    },
  ],
  [
    "a 503",
    async (page, width) => {
      await openPuzzles(page, {
        width,
        extra: {
          "GET /puzzles": {
            status: 503,
            data: null,
            error: "service_unavailable",
          },
        },
      });
      await expect(page.getByRole("alert")).toContainText("unavailable");
    },
  ],
];

for (const [name, reach] of states) {
  for (const width of [320, 375, 1280]) {
    test(`${name} is readable, with every link, button, select and summary 44 pixels tall, top bar included, at ${width} pixels`, async ({
      page,
    }) => {
      await reach(page, width);
      await page.evaluate(() => document.fonts.ready);

      await expectReadable(page.locator("body"));
      const targets = page
        .locator("header, main")
        .locator("a, button, select, summary");
      for (const target of await targets.all()) {
        expect((await target.boundingBox())?.height).toBeGreaterThanOrEqual(
          TARGET,
        );
      }
    });
  }
}

test("every state loads under the Content Security Policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);

  const { response } = await openPuzzles(page, {
    attempt: { data: revealed },
    batches: [
      aBatch([aPuzzle()]),
      aBatch([], { new: 0, next_due_at: NEXT_DUE }),
    ],
  });
  await showFirstPuzzle(page);
  expect(response?.headers()["content-security-policy"]).toContain(
    "default-src 'self'",
  );
  await page.getByRole("button", { name: "Hint: what went wrong" }).click();
  await page.getByRole("button", { name: "Show the answer" }).click();
  await expect(theAnswer(page)).toBeVisible();
  await page.getByRole("button", { name: "Next puzzle" }).click();
  await expect(page.getByText("You're done for now")).toBeVisible();
  await expectNoViolations(page, violations);
});

for (const width of [320, 1280]) {
  test(`every control shows a ring on all four sides when keyboard-focused, at ${width} pixels`, async ({
    page,
  }) => {
    await openPuzzles(page, { width });
    await showFirstPuzzle(page);

    for (const [name, control] of [
      ["the type filter", page.getByLabel("What went wrong")],
      ["the phase filter", page.getByLabel("Phase of the game")],
      [
        "the hint button",
        page.getByRole("button", { name: "Hint: what went wrong" }),
      ],
      [
        "Show the answer",
        page.getByRole("button", { name: "Show the answer" }),
      ],
      ["the pieces summary", page.getByText("Pieces on the board")],
    ] as const) {
      await test.step(name, () => expectFocusRing(page, control, ALL_EDGES));
    }

    await play(page, "d2d3");
    await expect(theAnswer(page)).toBeVisible();
    await expectFocusRing(
      page,
      page.getByRole("button", { name: "Next puzzle" }),
      ALL_EDGES,
    );
    await expectFocusRing(
      page,
      page.getByRole("link", { name: "Open this game" }),
      ["left"],
    );
  });
}

for (const width of WIDTHS) {
  for (const [name, reach] of [states[0], states[3]] as const) {
    test(`${name} never scrolls sideways at ${width} pixels, and its squares stay 32 pixels wide or more where they can`, async ({
      page,
    }) => {
      await reach(page, width);

      const fits = await page.evaluate(() => ({
        page: document.documentElement.scrollWidth <= window.innerWidth,
        header: [...document.querySelectorAll("header a, header button")].map(
          (control) => {
            const box = control.getBoundingClientRect();
            return box.left >= 0 && box.right <= window.innerWidth;
          },
        ),
        squares: [...document.querySelectorAll("[data-square]")].map(
          (square) => square.getBoundingClientRect().width,
        ),
      }));
      expect(fits.page).toBe(true);
      expect(fits.header.every(Boolean)).toBe(true);
      expect(fits.squares).toHaveLength(64);
      if (width >= 320) {
        expect(Math.min(...fits.squares)).toBeGreaterThanOrEqual(MIN_SQUARE);
      }
    });
  }
}

test("at 320 pixels the longest move in the list fits without scrolling sideways", async ({
  page,
}) => {
  await openPuzzles(page, {
    width: 320,
    batches: [
      aBatch([
        aPuzzle({
          fen: "1rr1k3/P7/8/8/8/8/8/4K3 w - - 0 1",
          previous_move: null,
          previous_san: null,
        }),
      ]),
    ],
  });
  await showFirstPuzzle(page);
  const labels = await yourMove(page).locator("option").allTextContents();
  const longest = labels.reduce((a, b) => (b.length > a.length ? b : a));
  await yourMove(page).selectOption({ label: longest });

  const { scroll, view } = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    view: document.documentElement.clientWidth,
  }));
  expect(scroll).toBeLessThanOrEqual(view);
});

for (const [width, height] of [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const) {
  test(`the puzzle page moves by 0.1 at most when its answer and its font arrive after the first paint, at ${width} pixels`, async ({
    page,
  }) => {
    await page.route("**/*.woff2", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, FONT_DELAY_MS));
      await route.fallback();
    });
    await openPuzzles(page, { width, height, delayMs: SLOW_ANSWER_MS });
    await showFirstPuzzle(page);
    await page.waitForFunction(() =>
      [...document.fonts].some(
        (face) => /^"?Archivo"?$/.test(face.family) && face.status === "loaded",
      ),
    );

    await expectLittleShift(page);
  });
}

for (const [width, height] of [
  [320, 568],
  [375, 667],
] as const) {
  test(`the result of a tapped move is on screen with no scrolling, even with the board at the foot of the screen, at ${width} by ${height}`, async ({
    page,
  }) => {
    await openPuzzles(page, { width, height, attempt: { data: wrong } });
    const plate = await showFirstPuzzle(page);
    await plate.evaluate((node) => node.scrollIntoView({ block: "end" }));

    await page.locator("[data-tap='f3']").click();
    await page.locator("[data-tap='e5']").click();

    await expect(page.getByText(/^Not quite\./)).toBeInViewport({ ratio: 1 });
  });
}

test("the daily limit notice is on screen after the tap, even with the board at the foot of the screen, at 320 by 568", async ({
  page,
}) => {
  await openPuzzles(page, {
    width: 320,
    height: 568,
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

  await expect(page.getByRole("alert")).toContainText(
    "today's limit of 100 move checks",
  );
  await expect(page.getByRole("alert")).toBeInViewport({ ratio: 1 });
});

test("a puzzle is solved with the keyboard alone, and focus is never on the page body", async ({
  page,
}) => {
  const { calls } = await openPuzzles(page, {
    batches: [
      aBatch([aPuzzle(), aBlackPuzzle()]),
      aBatch([], { new: 0, next_due_at: NEXT_DUE }),
    ],
    attempt: (body) => ({
      data: (body as { move: string | null }).move === null ? revealed : solved,
    }),
  });
  await showFirstPuzzle(page);
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toBeFocused();
  await page.evaluate(() => {
    const seen = { onBody: 0 };
    Object.assign(window, { seenOnBody: seen });
    setInterval(() => {
      if (document.activeElement === document.body) seen.onBody += 1;
    }, 2);
  });

  const nextStop = async (target: ReturnType<Page["locator"]>) => {
    for (let step = 0; step < 8; step += 1) {
      await page.keyboard.press("Tab");
      if (await target.evaluate((node) => node === document.activeElement)) {
        return;
      }
    }
    throw new Error("the keyboard never reached the control");
  };

  await nextStop(yourMove(page));
  await page.keyboard.type("Pawn d2 to d3");
  await expect(yourMove(page)).toHaveValue("d2d3");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Play" })).toBeFocused();
  await page.keyboard.press("Enter");

  await expect(theAnswer(page)).toBeFocused();
  await expect(page.getByText(/^Solved\./)).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Next puzzle" })).toBeFocused();
  await page.keyboard.press("Enter");

  await expect(
    page.getByRole("heading", { level: 2, name: "Puzzle 2 of 2" }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(yourMove(page)).toBeFocused();
  await nextStop(page.getByRole("button", { name: "Hint: what went wrong" }));
  await page.keyboard.press("Enter");
  await expect(page.getByText(/^Hint 1:/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Hint: which piece" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByText(/^Hint 2:/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "No more hints" }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("button", { name: "Show the answer" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");

  await expect(theAnswer(page)).toBeFocused();
  await expect(page.getByText("Here is the answer.")).toBeVisible();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { level: 2, name: "You're done for now" }),
  ).toBeFocused();

  expect(
    await page.evaluate(
      () =>
        (window as unknown as { seenOnBody: { onBody: number } }).seenOnBody
          .onBody,
    ),
  ).toBe(0);
  expect(
    attemptBodies(calls).map(({ move, wrong_tries }) => [move, wrong_tries]),
  ).toEqual([
    ["d2d3", 0],
    [null, 0],
  ]);
});

test("a move that could not be checked is said so, is not counted as wrong, and the try goes on", async ({
  page,
}) => {
  let asked = 0;
  const { calls } = await openPuzzles(page, {
    attempt: () => ({ data: asked++ === 0 ? notChecked("busy") : solved }),
  });
  await showFirstPuzzle(page);

  await play(page, "d2d3");
  await expect(
    page.getByRole("status").filter({ hasText: /counted/ }),
  ).toContainText(
    "We couldn't check that move because another check was running. It wasn't counted as wrong. Try it again.",
  );
  await expect(theAnswer(page)).toHaveCount(0);
  await expect(yourMove(page)).toBeFocused();
  await play(page, "d2d3");

  await expect(theAnswer(page)).toBeFocused();
  expect(attemptBodies(calls).map((body) => body.wrong_tries)).toEqual([0, 0]);
});

test("the daily check limit leaves the try open, counts nothing, and the answer can still be shown", async ({
  page,
}) => {
  const { calls } = await openPuzzles(page, {
    attempt: (body) =>
      (body as { move: string | null }).move === null
        ? { data: revealed }
        : {
            status: 429,
            data: null,
            error: "daily_puzzle_check_limit",
            headers: { "retry-after": "3600" },
          },
  });
  await showFirstPuzzle(page);

  await play(page, "d2d3");
  await expect(page.getByRole("alert")).toContainText(
    "You've reached today's limit of 100 move checks. They start again tomorrow (UTC). You can still show the answer.",
  );
  await expect(page.getByRole("alert")).not.toContainText(
    "Request ID: undefined",
  );
  await expect(theAnswer(page)).toHaveCount(0);
  await page.getByRole("button", { name: "Show the answer" }).click();

  await expect(theAnswer(page)).toBeFocused();
  expect(attemptBodies(calls).map((body) => body.wrong_tries)).toEqual([0, 0]);
});

test("the read limit is said in words, with no retry, and the batch is asked for once", async ({
  page,
}) => {
  const { calls } = await openPuzzles(page, {
    extra: {
      "GET /puzzles": { status: 429, data: null, error: "rate_limited" },
    },
  });
  await expect(page.getByRole("alert")).toContainText(
    "You've asked for this too often. Try again in a minute.",
  );
  await page.waitForTimeout(1500);
  await page.evaluate(() => {
    document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
  });
  await page.waitForTimeout(500);

  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
  expect(calls.filter((call) => call.key === "GET /puzzles")).toHaveLength(1);
});

test("the board's label and caption name neither the game's move nor the better move until the answer", async ({
  page,
}) => {
  await openPuzzles(page);
  const plate = await showFirstPuzzle(page);

  const label = await plate.getAttribute("aria-label");
  const caption = await page
    .locator("p[aria-hidden='true']")
    .first()
    .textContent();
  expect(label).toBe("Chess board. White to move after Bc5.");
  expect(caption).toBe("White to move after Bc5.");

  await play(page, "d2d3");
  await expect(theAnswer(page)).toBeVisible();
  await expect(plate).toHaveAttribute(
    "aria-label",
    /The better move was d3\. In the game you played Nxe5\./,
  );
});

test("the Weak spots page links to the puzzles", async ({ page }) => {
  await openPuzzles(page, {
    extra: {
      "GET /weaknesses": {
        data: { games: 0, phases: [], types: [], goals: [] },
      },
    },
  });
  await page.goto("/weaknesses");

  await page.getByRole("link", { name: "Practice puzzles" }).click();

  await expect(page).toHaveURL(/\/puzzles$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Practice puzzles" }),
  ).toBeFocused();
});
