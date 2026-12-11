import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import reviewedGame from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi, gamesMeta } from "./fakeApi";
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
  type UserName,
} from "./signedIn";

const aLinkedAccount = {
  site: "lichess",
  username: "bee",
  last_synced_at: null,
  verified_at: "2026-12-11T10:00:00Z",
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
    {
      site: "lichess",
      username: "alice",
      last_synced_at: null,
      verified_at: "2026-12-11T10:00:00Z",
    },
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

const GAME_ID = "00000000-0000-4000-8000-0000000000a1";
const textOfA = "Won as White, Rapid, 850 vs 872, Dec 7";
const textOfB = "Won as White, Rapid, 1500 vs 1488, Dec 7";

function gameOf(user: UserName) {
  const [mine, theirs] = user === "a" ? [850, 872] : [1500, 1488];
  return {
    id: GAME_ID,
    site: "chesscom",
    external_id: "live-1",
    played_at: "2026-12-07T12:00:00Z",
    time_class: "rapid",
    user_color: "white",
    result: "win",
    user_rating: mine,
    opponent_rating: theirs,
    analysis_status: "none",
    analysis_error: null,
    counts: null,
    opening: null,
  };
}

const gameListAnswers = {
  "GET /chess-accounts": {
    data: [{ site: "chesscom", username: "rook", last_synced_at: null }],
  },
  "GET /goals": (_body: unknown, token: string | undefined) => ({
    data: goalsFor(token),
  }),
  "GET /syncs/latest": { data: null },
  "GET /games": (_body: unknown, token: string | undefined) => ({
    data: [gameOf(token === users.b.token ? "b" : "a")],
    meta: gamesMeta(),
  }),
};

async function takenOverByB(first: Page, second: Page) {
  await signInAsB(second);
  await expect(first.getByText(textOfB)).toBeVisible();
  await first.waitForTimeout(500);
}

test("a Sync pressed for one user sends nothing for another who signs in while it runs", async ({
  context,
}) => {
  const { first, second } = await tabsOfOneBrowser(context);
  const calls = await answerApi(first, gameListAnswers);
  const answerSync = await holdRequest(first, calls, "POST", "/syncs", {
    id: "00000000-0000-4000-8000-0000000000aa",
    site: "chesscom",
    status: "running",
    imported_count: 77,
    skipped_count: 0,
    error_code: null,
  });
  await answerAuth(first, signInAs("a"));
  await first.goto("/games");
  await expect(first.getByText(textOfA)).toBeVisible();
  await expect(
    first.getByRole("button", { name: "Sync chess.com" }),
  ).toBeEnabled();
  await first.getByRole("button", { name: "Sync chess.com" }).click();
  await expect
    .poll(() => calls.some((call) => call.key === "POST /syncs"))
    .toBe(true);

  await takenOverByB(first, second);
  const before = calls.length;
  answerSync();
  await first.waitForTimeout(1000);

  expect(calls.slice(before)).toEqual([]);
  const writes = calls
    .filter((call) => call.key.split(" ")[0] !== "GET")
    .map((call) => `${call.key} as ${call.token}`);
  expect(writes).toEqual([`POST /syncs as ${users.a.token}`]);
  await expect(first.getByText(/77 games/)).toHaveCount(0);
});

for (const outcome of ["answered", "refused"] as const) {
  test(`a review ${outcome} for one user on the list changes nothing for another who signs in while it runs`, async ({
    context,
  }) => {
    const { first, second } = await tabsOfOneBrowser(context);
    const calls = await answerApi(first, gameListAnswers);
    const answerReview = await holdRequest(
      first,
      calls,
      "POST",
      `/games/${GAME_ID}/analysis`,
      { id: GAME_ID, analysis_status: "queued" },
      outcome === "refused"
        ? { status: 503, code: "service_unavailable" }
        : undefined,
    );
    await answerAuth(first, signInAs("a"));
    await first.goto("/games");
    await first.getByRole("button", { name: `Review: ${textOfA}` }).click();
    await expect
      .poll(() => calls.some((call) => call.key.endsWith("/analysis")))
      .toBe(true);

    await takenOverByB(first, second);
    const before = calls.length;
    answerReview();
    await first.waitForTimeout(1000);

    expect(calls.slice(before)).toEqual([]);
    await expect(first.getByText("Not reviewed")).toBeVisible();
    await expect(first.getByText("Waiting for review")).toHaveCount(0);
    await expect(first.getByRole("alert")).toHaveCount(0);
    const writes = calls
      .filter((call) => call.key.split(" ")[0] !== "GET")
      .map((call) => `${call.key} as ${call.token}`);
    expect(writes).toEqual([
      `POST /games/${GAME_ID}/analysis as ${users.a.token}`,
    ]);
  });
}

const reviewedId = reviewedGame.id;
const unreviewed = {
  ...reviewedGame,
  analysis_status: "none",
  analysis_error: null,
  counts: null,
  win_chances: [],
  flagged: [],
};

for (const [button, game] of [
  ["Review this game", unreviewed],
  [
    "Try again",
    {
      ...unreviewed,
      analysis_status: "failed",
      analysis_error: "engine_failed",
    },
  ],
] as const) {
  test(`a review asked for with ${button} on the game page changes nothing for another who signs in while it runs`, async ({
    context,
  }) => {
    const { first, second } = await tabsOfOneBrowser(context);
    const calls = await answerApi(first, {
      ...answers,
      "GET /goals": { data: [] },
      [`GET /games/${reviewedId}`]: (_body, token) =>
        token === users.b.token
          ? { status: 404, data: null, error: "not_found" }
          : { data: game },
    });
    const answerReview = await holdRequest(
      first,
      calls,
      "POST",
      `/games/${reviewedId}/analysis`,
      null,
      { status: 503, code: "service_unavailable" },
    );
    await answerAuth(first, signInAs("a"));
    await first.goto(`/games/${reviewedId}`);
    await first.getByRole("button", { name: button }).click();
    await expect
      .poll(() => calls.some((call) => call.key.endsWith("/analysis")))
      .toBe(true);

    await signInAsB(second);
    await expect(
      first.getByRole("heading", { level: 1, name: "Game not found" }),
    ).toBeVisible();
    await first.waitForTimeout(500);
    const before = calls.length;
    answerReview();
    await first.waitForTimeout(1000);

    expect(calls.slice(before)).toEqual([]);
    await expect(
      first.getByRole("heading", { level: 1, name: "Game not found" }),
    ).toBeVisible();
    await expect(first.getByRole("alert")).toHaveCount(0);
    const writes = calls
      .filter((call) => call.key.split(" ")[0] !== "GET")
      .map((call) => `${call.key} as ${call.token}`);
    expect(writes).toEqual([
      `POST /games/${reviewedId}/analysis as ${users.a.token}`,
    ]);
  });
}
