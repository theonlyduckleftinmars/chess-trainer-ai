import { expect, test, type Page } from "@playwright/test";
import {
  answerBoardVision,
  unlocking,
  unlockingFor,
} from "./boardVisionProgress";
import { answerApi } from "./fakeApi";
import { aBatch } from "./puzzlesData";
import { answerAuth, seed, signInAs } from "./signedIn";

const POST = "POST /board-vision/answers";
const FIND = "/board-vision/session/fw";

type Failing = (attempt: number) => { status: number; error: string } | null;

async function open(page: Page, path: string, failing?: Failing) {
  await page.setViewportSize({ width: 1280, height: 900 });
  const boardVision = answerBoardVision(unlockingFor(path));
  let attempt = 0;
  const calls = await answerApi(page, {
    "GET /puzzles": { data: aBatch() },
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
    ...boardVision.answers,
    [POST]: (body) => {
      attempt += 1;
      const refusal = failing?.(attempt);
      if (refusal) return { ...refusal, data: null };
      return boardVision.answers[POST](body);
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toBeAttached();
  return { ...boardVision, posts: () => calls.filter((c) => c.key === POST) };
}

const asked = async (page: Page) =>
  (await page.getByTestId("prompt").textContent()) ?? "";
const count = (page: Page) =>
  page.getByRole("region", { name: "This session" }).getByText(/^\d+ of 20$/);

async function answerRight(page: Page, answers: number) {
  for (let at = 1; at <= answers; at += 1) {
    await expect(count(page)).toHaveText(`${at} of 20`);
    await page.locator(`[data-square="${await asked(page)}"]`).click();
  }
}

const learning = (page: Page) =>
  page.getByRole("list", { name: "Key" }).getByRole("listitem").nth(1);

test("a Find session saves its answers ten at a time with the player's own day, and the hub shows them, even after a reload", async ({
  page,
}) => {
  const { posts } = await open(page, FIND);
  const day = await page.evaluate(() => {
    const now = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  });

  await answerRight(page, 20);

  await expect(page).toHaveURL(/\/board-vision\/done$/);
  await expect(page.getByText("Progress saved.")).toBeVisible();
  const sent = posts().map(
    (call) => call.body as { answers: unknown[]; played_on: string },
  );
  expect(sent.map((body) => body.answers.length)).toEqual([10, 10]);
  expect(sent.map((body) => body.played_on)).toEqual([day, day]);
  expect(posts().map((call) => call.token?.slice(0, 8))).toEqual([
    "access-a",
    "access-a",
  ]);

  await page.getByRole("link", { name: "Back to Board vision" }).click();

  await expect(learning(page)).not.toHaveText("Learning0");
  await expect(page.getByText(/coming soon/i)).toHaveCount(0);
  const shown = await learning(page).textContent();

  await page.reload();

  await expect(
    page.getByRole("heading", { level: 2, name: /^Find the square/ }),
  ).toBeVisible();
  await expect(learning(page)).toHaveText(shown ?? "");
});

test("leaving a session by the link back saves the answers made so far", async ({
  page,
}) => {
  const { posts } = await open(page, FIND);
  await answerRight(page, 3);
  await expect(count(page)).toHaveText("4 of 20");

  await page.getByRole("link", { name: "Board vision" }).click();

  await expect(page).toHaveURL(/\/board-vision$/);
  await expect.poll(() => posts().length).toBe(1);
  expect((posts()[0]!.body as { answers: unknown[] }).answers).toHaveLength(3);
});

test("a save the server refuses is told in words, and the end page stays", async ({
  page,
}) => {
  const { posts } = await open(page, FIND, () => ({
    status: 422,
    error: "stage_locked",
  }));
  await answerRight(page, 2);

  await page.getByRole("button", { name: "End session" }).click();

  const alert = page.getByRole("alert");
  await expect(alert).toContainText(
    "Couldn't save this session. That step isn't open yet, so those answers were not counted.",
  );
  await expect(alert).not.toContainText("stage_locked");
  await expect(
    page.getByRole("heading", { level: 1, name: "Session ended." }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "What moved up" }),
  ).toBeVisible();
  expect(posts()).toHaveLength(1);
});

test("a session whose first batch is refused and second is saved says so on the end page and the hub, and never says it was saved", async ({
  page,
}) => {
  const { posts, store } = await open(page, FIND, (attempt) =>
    attempt === 1 ? { status: 422, error: "stage_locked" } : null,
  );

  await answerRight(page, 20);

  await expect(page).toHaveURL(/\/board-vision\/done$/);
  const alert = page.getByRole("alert");
  await expect(alert).toContainText(
    "Couldn't save this session. That step isn't open yet, so those answers were not counted.",
  );
  await expect(alert).not.toContainText("stage_locked");
  await expect.poll(() => posts().length).toBe(2);
  await expect.poll(() => store.bodies.length).toBe(1);
  await expect(page.getByText("Progress saved.")).toHaveCount(0);

  await page.getByRole("link", { name: "Back to Board vision" }).click();

  await expect(
    page.getByRole("heading", { level: 2, name: /^Find the square/ }),
  ).toBeVisible();
  await expect(page.getByRole("alert")).toContainText(
    "Couldn't save this session.",
  );
  await expect(page.getByText("Progress saved.")).toHaveCount(0);
});

test("a save that fails on the server is tried again with the same body and then saved", async ({
  page,
}) => {
  const { posts } = await open(page, FIND, (attempt) =>
    attempt === 1 ? { status: 503, error: "service_unavailable" } : null,
  );
  await answerRight(page, 2);

  await page.getByRole("button", { name: "End session" }).click();

  await expect(page.getByText("Not saved yet, retrying.")).toBeVisible();
  await expect(
    page.getByRole("heading", { level: 1, name: "Session ended." }),
  ).toBeVisible();
  await expect(page.getByText("Progress saved.")).toBeVisible({
    timeout: 10_000,
  });
  expect(posts()).toHaveLength(2);
  expect(posts()[1]!.body).toEqual(posts()[0]!.body);
});

test("the hub of a learner with everything mastered takes the next check from the saved date", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const boardVision = answerBoardVision(unlocking("mix"));
  await answerApi(page, {
    "GET /puzzles": { data: aBatch() },
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
    ...boardVision.answers,
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");

  await page.goto("/board-vision");

  await expect(
    page.getByRole("region", { name: "Board vision mastered" }),
  ).toContainText("Next check in about 3 weeks.");
});
