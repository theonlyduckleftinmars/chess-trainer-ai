import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { SESSION_KEY, padBeforeSessionWrites } from "./storage";
import {
  answerAuth,
  goalsFor,
  goalText,
  holdRequest,
  seed,
  sessionOf,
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

test("two tabs of one user that both get a 401 stay signed in when auth-js discards one of the refreshes", async ({
  browser,
}) => {
  const context = await browser.newContext();
  const pages: Page[] = [];
  let refreshes = 0;
  for (let tab = 0; tab < 2; tab++) {
    const page = await context.newPage();
    await answerApi(page, {
      ...answers,
      "GET /goals": (_body, token) =>
        token === users.a.token
          ? { status: 401, data: null }
          : { data: goalsFor(users.a.token) },
      "GET /chess-accounts": (_body, token) =>
        token === users.a.token ? { status: 401, data: null } : { data: [] },
    });
    await answerAuth(page, async (call) => {
      if (call.grant !== "refresh_token") return signInAs("a")(call);
      refreshes += 1;
      const mine = refreshes;
      await new Promise((resolve) =>
        setTimeout(resolve, mine === 1 ? 200 : 600),
      );
      return {
        status: 200,
        body: sessionOf("a", `${users.a.token}-renewed-${mine}`),
      };
    });
    await seed(page, "a");
    pages.push(page);
  }

  await Promise.all(pages.map((page) => page.goto("/settings")));

  for (const page of pages) {
    await expect(page.getByText(goalText("a"))).toBeVisible();
    await expect(page.getByText("You are signed out")).toHaveCount(0);
  }
  expect(await storedUser(pages[0])).toBe(users.a.id);
  await context.close();
});

test("a tab shows the user storage holds when the last message names someone else", async ({
  context,
}) => {
  const first = await context.newPage();
  const other = await context.newPage();
  const calls = await answerApi(first, answers);
  await answerAuth(first, signInAs("a"));
  await seed(first, "a");
  await first.goto("/settings");
  await expect(first.getByText(goalText("a"))).toBeVisible();
  await other.goto("/favicon.svg");
  const before = calls.length;

  await other.evaluate(
    ([key, b, c]) => {
      const channel = new BroadcastChannel(key);
      localStorage.setItem(key, b);
      localStorage.setItem(key, c);
      channel.postMessage({ event: "SIGNED_IN", session: JSON.parse(c) });
      channel.postMessage({ event: "SIGNED_IN", session: JSON.parse(b) });
    },
    [
      SESSION_KEY,
      JSON.stringify(sessionOf("b")),
      JSON.stringify(sessionOf("c")),
    ],
  );

  await expect(first.getByText(goalText("c"))).toBeVisible({ timeout: 6000 });
  await expect(first.getByText(goalText("a"))).toHaveCount(0);
  expect(await storedUser(first)).toBe(users.c.id);
  const tokens = calls.slice(before).map((call) => call.token);
  expect(tokens).toContain(users.c.token);
  expect(tokens).not.toContain(users.a.token);
});
