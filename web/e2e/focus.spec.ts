import { expect, test, type Page } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { answerAuth, holdRequest, seed, signInAs } from "./signedIn";

const ACCOUNT = { site: "chesscom", username: "rook_roller" };
const GOAL = {
  site: "chesscom",
  time_class: "rapid",
  current_rating: 850,
  goal_rating: 1000,
};
const RUNNING = {
  id: "00000000-0000-4000-8000-0000000000aa",
  site: "chesscom",
  status: "running",
  imported_count: 0,
  skipped_count: 0,
  error_code: null,
};

function afterTwoFrames(page: Page) {
  // Chrome moves the focus off a disabled button when it next renders
  return page.evaluate(
    () =>
      new Promise<void>((done) =>
        requestAnimationFrame(() => requestAnimationFrame(() => done())),
      ),
  );
}

async function signedInOn(
  page: Page,
  answers: Parameters<typeof answerApi>[1],
) {
  const calls = await answerApi(page, answers);
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  return calls;
}

test("pressing Sync with the keyboard leaves the focus on the button while the sync starts", async ({
  page,
}) => {
  const calls = await signedInOn(page, {
    "GET /chess-accounts": {
      data: [{ ...ACCOUNT, last_synced_at: "2026-12-08T10:00:00Z" }],
    },
    "GET /goals": { data: [GOAL] },
    "GET /syncs/latest": { data: null },
    "GET /games": { data: [], meta: { next_cursor: null } },
  });
  const answerSync = await holdRequest(page, calls, "POST", "/syncs", RUNNING);
  await page.goto("/games");
  const sync = page.getByRole("button", { name: "Sync chess.com" });
  await expect(sync).toBeEnabled();
  await sync.focus();

  await page.keyboard.press("Enter");
  await expect
    .poll(() => calls.some((call) => call.key === "POST /syncs"))
    .toBe(true);

  await afterTwoFrames(page);
  await expect(sync).toBeFocused();
  answerSync();
  await expect(page.getByText("Importing... 0 games so far.")).toBeVisible();
  await afterTwoFrames(page);
  await expect(sync).toBeFocused();
});

test("pressing Link and import with the keyboard leaves the focus on the button while it links", async ({
  page,
}) => {
  const calls = await signedInOn(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
  });
  const answerLink = await holdRequest(
    page,
    calls,
    "PUT",
    "/chess-accounts/chesscom",
    { ...ACCOUNT, last_synced_at: null },
  );
  await page.goto("/games");
  await page.getByLabel("Username").fill(ACCOUNT.username);
  const link = page.getByRole("button", { name: "Link and import" });
  await link.focus();

  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Linking..." })).toBeVisible();

  await afterTwoFrames(page);
  await expect(page.getByRole("button", { name: "Linking..." })).toBeFocused();
  answerLink();
});

test("pressing Save goal with the keyboard leaves the focus on the button while it saves", async ({
  page,
}) => {
  const calls = await signedInOn(page, {
    "GET /chess-accounts": {
      data: [{ ...ACCOUNT, last_synced_at: null }],
    },
    "GET /goals": { data: [GOAL] },
  });
  const answerSave = await holdRequest(
    page,
    calls,
    "PUT",
    "/goals/chesscom/rapid",
    { ...GOAL, goal_rating: 1100 },
  );
  await page.goto("/settings");
  await page
    .getByRole("button", { name: "Change chess.com Rapid goal" })
    .click();
  await page.getByLabel("Goal rating").fill("1100");
  await page.getByRole("button", { name: "Save goal" }).focus();

  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Saving..." })).toBeVisible();

  await afterTwoFrames(page);
  await expect(page.getByRole("button", { name: "Saving..." })).toBeFocused();
  answerSave();
});
