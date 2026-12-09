import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { padBeforeSessionWrites } from "./storage";
import {
  answerAuth,
  goalsFor,
  goalText,
  holdRequest,
  seed,
  signInAs,
  storedUser,
  users,
} from "./signedIn";

const aLinkedAccount = {
  site: "lichess",
  username: "bee",
  last_synced_at: null,
};

const answers = {
  "GET /chess-accounts": { data: [] },
  "GET /goals": (_body: unknown, token: string | undefined) => ({
    data: goalsFor(token),
  }),
  "GET /syncs/latest": { data: null },
};

async function tabsOfOneBrowser(context: BrowserContext) {
  const first = await context.newPage();
  const second = await context.newPage();
  await padBeforeSessionWrites(second);
  await answerApi(second, answers);
  await answerAuth(second, signInAs("b"));
  await second.goto("/sign-in");
  await seed(first, "a");
  return { first, second };
}

async function signInAsB(second: Page) {
  await second.getByLabel("Email").fill(users.b.email);
  await second.getByLabel("Password").fill("a long enough password");
  await second.getByRole("button", { name: "Sign in" }).click();
  await expect(second.getByRole("heading", { level: 1 })).not.toHaveText(
    "Sign in",
  );
}

test("a link started for one user sends nothing for another who signs in while it runs", async ({
  context,
}) => {
  const { first, second } = await tabsOfOneBrowser(context);
  const calls = await answerApi(first, {
    ...answers,
    "GET /chess-accounts": (_body, token) => ({
      data: token === users.b.token ? [aLinkedAccount] : [],
    }),
    "GET /goals": { data: [] },
    "POST /syncs": {
      status: 202,
      data: {
        id: "00000000-0000-4000-8000-0000000000aa",
        site: "lichess",
        status: "queued",
        imported_count: 0,
        skipped_count: 0,
        error_code: null,
      },
    },
  });
  const answerLink = await holdRequest(
    first,
    calls,
    "PUT",
    "/chess-accounts/lichess",
    { site: "lichess", username: "alice", last_synced_at: null },
  );
  await answerAuth(first, signInAs("a"));
  await first.goto("/welcome");
  await first.getByLabel("Lichess").check();
  await first.getByLabel("Username").fill("alice");
  await first.getByRole("button", { name: "Link and import" }).click();
  await expect
    .poll(() => calls.some((call) => call.key.startsWith("PUT")))
    .toBe(true);

  await signInAsB(second);
  await expect(first.getByText("The import hasn't started.")).toBeVisible();
  answerLink();
  await first.waitForTimeout(1000);

  const writes = calls
    .filter((call) => call.key.split(" ")[0] !== "GET")
    .map((call) => `${call.key} as ${call.token}`);
  expect(writes).toEqual([`PUT /chess-accounts/lichess as ${users.a.token}`]);
  await expect(first.getByText("The import hasn't started.")).toBeVisible();
  await expect(first.getByText(/alice/)).toHaveCount(0);
});

test("a deletion that A confirmed does not sign out B, who took over the tab while it ran", async ({
  context,
}) => {
  const { first, second } = await tabsOfOneBrowser(context);
  const calls = await answerApi(first, answers);
  const answerDelete = await holdRequest(
    first,
    calls,
    "DELETE",
    "/account",
    null,
  );
  await answerAuth(first, signInAs("a"));
  await first.goto("/settings");
  await expect(first.getByText(goalText("a"))).toBeVisible();
  await first.getByRole("button", { name: "Delete my account" }).click();
  const dialog = first.getByRole("dialog", { name: "Delete your account?" });
  await dialog.getByLabel("Type DELETE to confirm").fill("DELETE");
  await dialog.getByRole("button", { name: "Delete my account" }).click();
  await expect
    .poll(() => calls.some((call) => call.key === "DELETE /account"))
    .toBe(true);

  await signInAsB(second);
  await expect(first.getByText(goalText("b"))).toBeVisible();
  answerDelete();
  await first.waitForTimeout(1000);

  await expect(first.getByText(goalText("b"))).toBeVisible();
  await expect(
    first.getByText("Your account and data were deleted."),
  ).toHaveCount(0);
  expect(await storedUser(first)).toBe(users.b.id);
  expect(new URL(first.url()).pathname).toBe("/settings");
});
