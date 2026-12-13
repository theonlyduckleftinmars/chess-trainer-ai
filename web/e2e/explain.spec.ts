import { expect, test, type Page } from "@playwright/test";
import game from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi, API_ORIGIN } from "./fakeApi";
import { expectLittleShift, expectNoneMoved, holdAbove } from "./layoutShift";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { answerAuth, seed, signInAs } from "./signedIn";

const PATH = `/games/${game.id}`;
const POST = `POST ${PATH}/explanations`;
const BUTTON = "Explain in plain words";
const SENDS =
  "Explaining sends this move's facts (moves, squares and percentages, with no name or account) to an outside AI service.";
const LABEL =
  "Written by an AI model. Its moves, squares and numbers were checked. Its wording was not.";
const FIRST = game.flagged[0];
const lead = (explanation: string) =>
  explanation.replace(/ Better was \S+\.$/, "");
const PANEL = "Moves to look at";
const row = (page: Page, index: number) =>
  page.getByRole("heading", { level: 3 }).getByRole("button").nth(index);
const ANSWER_LENGTH = 400;
const TEXT =
  'Nd5 let the knight be taken. <b>Nxd5</b> <img src="x" onerror="window.pwned = 1"> was free.'.padEnd(
    ANSWER_LENGTH,
    " It also left the d-file open to the rook, so a second piece soon hung and the whole position fell apart for you.",
  );
const MIN_TARGET = 44;
const SLOW_ANSWER_MS = 800;
const AWAY_ANSWER_MS = 4000;
const NEAR_TOP_PX = 80;
const DESKTOP_WIDTH = 1280;
const available = { ...game, llm_available: true };
const answer = (
  text: string,
  source = "llm",
  reason: string | null = null,
) => ({
  data: { half_move: FIRST.half_move, text, source, reason },
});

async function openReview(page: Page, width: number, data: unknown = game) {
  await page.setViewportSize({ width, height: 900 });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await answerApi(page, { [`GET ${PATH}`]: { data } });
  await page.goto(PATH);
  await expect(page.locator("svg.recharts-surface")).toBeVisible();
}

const button = (page: Page) => page.getByRole("button", { name: BUTTON });

async function expectNoSidewaysScroll(page: Page) {
  const widths = await page.evaluate(() => ({
    page: document.documentElement.scrollWidth,
    window: window.innerWidth,
  }));
  expect(widths.page).toBeLessThanOrEqual(widths.window);
}

for (const [width, height] of [
  [320, 568],
  [375, 667],
  [DESKTOP_WIDTH, 800],
] as const) {
  test(`Explain asks for the move, waits, and shows a ${ANSWER_LENGTH}-character answer as plain text under the content security policy, moving nothing above the button, at ${width}×${height}`, async ({
    page,
  }) => {
    const violations = await watchForViolations(page);
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.setViewportSize({ width, height });
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    const calls = await answerApi(
      page,
      { [`GET ${PATH}`]: { data: available }, [POST]: answer(TEXT) },
      { delayMs: SLOW_ANSWER_MS },
    );
    await page.goto(PATH);
    await expect(button(page)).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await expect(page.getByText(SENDS)).toBeVisible();
    await expectReadable(page.locator("body"));
    const box = await button(page).boundingBox();
    expect(box?.height).toBeGreaterThanOrEqual(MIN_TARGET);
    expect(box?.width).toBeGreaterThanOrEqual(MIN_TARGET);

    await button(page).evaluate(
      (node, near) =>
        scrollTo(0, node.getBoundingClientRect().top + scrollY - near),
      NEAR_TOP_PX,
    );
    expect((await button(page).boundingBox())?.y).toBeLessThan(NEAR_TOP_PX + 1);
    const above = await holdAbove(button(page));
    const asked = await page.evaluate(() => performance.now());
    await button(page).click();
    await expect(button(page)).toHaveAttribute("aria-busy", "true");
    await expect(button(page)).toBeDisabled();
    await expect(page.locator("[aria-busy]")).toHaveCount(1);
    const mistakes = page.getByRole("region", { name: PANEL });
    await expect(mistakes.getByText(LABEL)).toBeVisible();

    await expect(
      mistakes.locator("p", { hasText: "Nd5 let the knight" }),
    ).toHaveText(TEXT);
    await expect(mistakes.locator("b, img")).toHaveCount(0);
    expect(await page.evaluate(() => "pwned" in window)).toBe(false);
    await expect(button(page)).toHaveCount(0);
    await expect(page.getByText(SENDS)).toHaveCount(0);
    await expect(mistakes.locator("[aria-live='polite']")).toContainText(TEXT);
    await expectNoneMoved(above);
    if (width === DESKTOP_WIDTH) await expectLittleShift(page, asked);
    await expectReadable(page.locator("body"));
    expect(calls.filter((call) => call.key === POST)).toEqual([
      expect.objectContaining({ body: { half_move: FIRST.half_move } }),
    ]);
    expect(errors).toEqual([]);
    await expectNoViolations(page, violations);
  });
}

test("Explain stays pending when you leave the mistake and come back before the answer, and sends one request", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await openReview(page, 375, available);
  const calls = await answerApi(
    page,
    { [`GET ${PATH}`]: { data: available }, [POST]: answer(TEXT) },
    { delayMs: AWAY_ANSWER_MS },
  );

  await button(page).click();
  await expect(button(page)).toBeDisabled();
  await row(page, 1).click();
  await expect(page.getByText(lead(game.flagged[1].explanation))).toBeVisible();
  await expect(button(page)).toHaveCount(1);
  await expect(button(page)).toBeEnabled();
  await row(page, 0).click();

  await expect(page.getByText(lead(FIRST.explanation))).toBeVisible();
  await expect(button(page)).toHaveCount(1);
  await expect(button(page)).toHaveAttribute("aria-busy", "true");
  await expect(button(page)).toBeDisabled();
  await button(page).click({ force: true });
  await expect(
    page
      .getByRole("region", { name: PANEL })
      .locator("p", { hasText: "Nd5 let the knight" }),
  ).toHaveText(TEXT);
  await expect(button(page)).toHaveCount(0);
  expect(calls.filter((call) => call.key === POST)).toHaveLength(1);
  await expectNoViolations(page, violations);
});

test("a game with no provider set up shows no Explain button and no line about sending", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await openReview(page, 375);

  await expect(page.getByRole("region", { name: PANEL })).toContainText(
    "5. Nd5",
  );
  await expect(button(page)).toHaveCount(0);
  await expect(page.getByText(SENDS)).toHaveCount(0);
  await expect(page.locator("[aria-live='polite']")).toHaveCount(0);
  await expectNoViolations(page, violations);
});

test("a stored answer is there with its label and no button, and does not scroll a phone sideways", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const stored = "a".repeat(300);
  await openReview(page, 320, {
    ...available,
    flagged: available.flagged.map((move, at) =>
      at === 0 ? { ...move, llm_explanation: stored } : move,
    ),
  });

  await expect(page.getByText(stored)).toBeVisible();
  await expect(page.getByText(LABEL)).toBeVisible();
  await expect(button(page)).toHaveCount(0);
  await expectNoSidewaysScroll(page);
  await expectReadable(page.locator("body"));
  await expectNoViolations(page, violations);
});

test("when the answer is the template, the standard explanation stays and the note says why", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await openReview(page, 375, available);
  await answerApi(page, {
    [`GET ${PATH}`]: { data: available },
    [POST]: answer(FIRST.explanation, "template", "timeout"),
  });

  await button(page).click();

  await expect(
    page.getByText(
      "The AI service isn't available right now, so the explanation above is the standard one. Try again later.",
    ),
  ).toBeVisible();
  await expect(page.getByText(lead(FIRST.explanation))).toHaveCount(1);
  await expect(page.getByText(LABEL)).toHaveCount(0);
  await expect(button(page)).toBeEnabled();
  await expectReadable(page.locator("body"));
  await expectNoViolations(page, violations);
});

for (const [name, reply, message] of [
  [
    "the daily limit",
    { status: 429, data: null, error: "daily_explanation_limit_reached" },
    "You've reached today's limit for AI explanations. They start again tomorrow (UTC).",
  ],
  [
    "a move that is gone",
    { status: 404, data: null, error: "not_found" },
    "That was already removed. Reload the page.",
  ],
  [
    "a move that is no longer flagged",
    { status: 422, data: null, error: "not_flagged" },
    "That move is no longer one of this game's mistakes. Reload the page.",
  ],
  [
    "a server error",
    { status: 500, data: null, error: "internal_error" },
    "Something went wrong on our side. Try again later.",
  ],
] as const) {
  test(`${name} is said in words, with the button kept`, async ({ page }) => {
    const violations = await watchForViolations(page);
    await openReview(page, 375, available);
    await answerApi(page, {
      [`GET ${PATH}`]: { data: available },
      [POST]: reply,
    });

    await button(page).click();

    const alert = page.getByRole("alert");
    await expect(alert).toContainText(message);
    await expect(alert).toContainText("Request ID: req-e2e");
    await expect(button(page)).toBeEnabled();
    await expectReadable(page.locator("body"));
    await expectNoViolations(page, violations);
  });
}

test("a lost connection is said in words, with the button kept", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await openReview(page, 375, available);
  await page.route(`${API_ORIGIN}${PATH}/explanations`, (route) =>
    route.abort(),
  );

  await button(page).click();

  await expect(page.getByRole("alert")).toContainText(
    "We couldn't reach the server. Check your connection and try again.",
  );
  await expect(button(page)).toBeEnabled();
  await expectReadable(page.locator("body"));
  await expectNoViolations(page, violations);
});
