import { expect, test, type Page } from "@playwright/test";
import { answerApi, answerSignIn, aSession, gamesMeta } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { padBeforeSessionWrites, SESSION_KEY } from "./storage";

const expectedHeaders = {
  "content-security-policy": [
    "default-src 'self'",
    "connect-src 'self' http://localhost:54399 http://localhost:54398",
    "frame-ancestors 'none'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
  ].join("; "),
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
};

async function visit(page: Page, path: string, heading: string) {
  const response = await page.goto(path);
  expect(response?.headers()).toMatchObject(expectedHeaders);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
  await expectReadable(page.locator("body"));
}

async function followLink(page: Page, fragment: string, heading: string) {
  await page.goto(`/auth/callback#${fragment}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
  await expect(page).toHaveURL("http://localhost:4173/auth/callback");
}

test("every page loads under the content security policy when signed out", async ({
  page,
}) => {
  const violations = await watchForViolations(page);

  await visit(page, "/", "Game review for chess.com and Lichess");
  await visit(page, "/sign-up", "Create your account");
  await visit(page, "/sign-in", "Sign in");
  await visit(page, "/forgot-password", "Forgot your password?");
  await visit(page, "/nowhere", "Page not found");
  await visit(page, "/reset-password", "Forgot your password?");
  expect(new URL(page.url()).pathname).toBe("/forgot-password");
  await visit(page, "/auth/callback", "Open the link again");
  await followLink(
    page,
    "type=magiclink&token_hash=placeholder",
    "Open the link again",
  );
  await followLink(
    page,
    "type=signup&token_hash=placeholder",
    "Confirm your email",
  );
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "We couldn't reach the sign-in service.",
  );
  await followLink(
    page,
    "type=recovery&token_hash=placeholder",
    "Reset your password",
  );
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.getByRole("button", { name: "Choose a new password" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "We couldn't reach the sign-in service.",
  );
  await visit(page, "/games", "Sign in");
  expect(new URL(page.url()).searchParams.get("redirect")).toBe("/games");

  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Enter your password.")).toBeVisible();
  await page.getByLabel("Email").fill("someone@example.com");
  await page.getByLabel("Password").fill("a long enough password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("Something went wrong");

  await expectNoViolations(page, violations);
});

test("every page loads under the content security policy when signed in", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const session = {
    access_token: "access",
    refresh_token: "refresh",
    token_type: "bearer",
    expires_in: 3600,
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    user: {
      id: "00000000-0000-4000-8000-000000000001",
      aud: "authenticated",
      app_metadata: {},
      user_metadata: {},
      created_at: "2026-12-08T00:00:00Z",
      email: "someone@example.com",
    },
  };
  await page.addInitScript(
    (stored) =>
      localStorage.setItem("supabase.auth.token", JSON.stringify(stored)),
    session,
  );

  await visit(page, "/games", "Your games");
  await visit(page, "/", "Your games");
  await visit(page, "/sign-in", "Your games");
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await visit(page, "/forgot-password", "Forgot your password?");
  await visit(page, "/reset-password", "Choose a new password");
  await expect(page.getByText("someone@example.com")).toBeVisible();
  await page.getByLabel("New password").fill("a long enough password");
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(page.getByLabel("New password")).toHaveAttribute("type", "text");
  await visit(
    page,
    "/auth/callback#type=signup&token_hash=placeholder",
    "Confirm your email",
  );
  expect(page.url()).toBe("http://localhost:4173/auth/callback");
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "We couldn't reach the sign-in service.",
  );
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();

  await expectNoViolations(page, violations);
});

async function signInLocally(page: Page) {
  await page.addInitScript(() =>
    localStorage.setItem(
      "supabase.auth.token",
      JSON.stringify({
        access_token: "access",
        refresh_token: "refresh",
        token_type: "bearer",
        expires_in: 3600,
        expires_at: Math.floor(Date.now() / 1000) + 3600,
        user: {
          id: "00000000-0000-4000-8000-000000000001",
          aud: "authenticated",
          app_metadata: {},
          user_metadata: {},
          created_at: "2026-12-08T00:00:00Z",
          email: "someone@example.com",
        },
      }),
    ),
  );
}

const sync = {
  id: "00000000-0000-4000-8000-0000000000aa",
  site: "chesscom",
  status: "running",
  imported_count: 5,
  skipped_count: 0,
  error_code: null,
};

test("the welcome page links an account, shows the import and saves a goal under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signInLocally(page);
  let linked: unknown[] = [];
  const calls = await answerApi(page, {
    "GET /chess-accounts": () => ({ data: linked }),
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: sync },
    "GET /games": { data: [], meta: gamesMeta() },
    "PUT /chess-accounts/chesscom": () => {
      linked = [
        { site: "chesscom", username: "rook_roller", last_synced_at: null },
      ];
      return { data: linked[0] };
    },
    "POST /syncs": { status: 202, data: sync },
    "PUT /goals/chesscom/rapid": {
      data: {
        site: "chesscom",
        time_class: "rapid",
        current_rating: 850,
        goal_rating: 1000,
      },
    },
  });

  await visit(page, "/welcome", "Welcome");
  await expect(
    page.getByRole("heading", { name: "Step 1 of 3: Link your games" }),
  ).toBeVisible();
  await page.getByLabel("Username").fill("Rook_Roller");
  await page.getByRole("button", { name: "Link and import" }).click();
  await expect(
    page.getByRole("heading", { name: "Step 2 of 3: Set a goal" }),
  ).toBeVisible();
  await expect(
    page.getByText(
      "Importing rook_roller's games from chess.com: 5 games so far.",
    ),
  ).toBeVisible();
  await expectReadable(page.locator("body"));
  await page.getByLabel("Rating now").fill("850");
  await page.getByLabel("Goal rating").fill("1000");
  await page.getByRole("button", { name: "Save and see my games" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Your games",
  );

  expect(calls.map((call) => call.key)).toEqual(
    expect.arrayContaining([
      "PUT /chess-accounts/chesscom",
      "POST /syncs",
      "PUT /goals/chesscom/rapid",
    ]),
  );
  expect(
    calls.find((c) => c.key === "PUT /goals/chesscom/rapid")?.body,
  ).toEqual({ current_rating: 850, goal_rating: 1000 });
  await expectNoViolations(page, violations);
});

test("the Lichess verify pages load under the content security policy and Lichess needs no new source", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signInLocally(page);
  let verified: string | null = null;
  const state = "s".repeat(43);
  const calls = await answerApi(page, {
    "GET /chess-accounts": () => ({
      data: [
        {
          site: "lichess",
          username: "rook_roller",
          last_synced_at: null,
          auto_sync_until: null,
          verified_at: verified,
        },
      ],
    }),
    "GET /goals": {
      data: [
        {
          site: "lichess",
          time_class: "rapid",
          current_rating: 850,
          goal_rating: 1000,
        },
      ],
    },
    "POST /chess-accounts/lichess/verify/start": {
      data: {
        authorize_url: `https://lichess.org/oauth?response_type=code&client_id=chess-coach&state=${state}`,
      },
    },
    "POST /chess-accounts/lichess/verify/finish": () => {
      verified = "2026-12-11T10:00:00Z";
      return {
        data: {
          site: "lichess",
          username: "rook_roller",
          last_synced_at: null,
          auto_sync_until: null,
          verified_at: verified,
        },
      };
    },
  });
  await page.route("https://lichess.org/**", async (route) => {
    const asked = new URL(route.request().url());
    await route.fulfill({
      status: 302,
      headers: {
        location: new URL(
          `/settings/lichess?code=liu_abc&state=${asked.searchParams.get("state")}`,
          page.url(),
        ).href,
      },
    });
  });

  await visit(page, "/settings", "Settings");
  await expect(
    page.getByText("Not verified, so syncing is paused."),
  ).toBeVisible();
  await expectReadable(page.getByRole("main"));
  await page.getByRole("button", { name: "Verify with Lichess" }).click();
  await expect(page.getByText("Verified", { exact: true })).toBeVisible();
  expect(new URL(page.url()).pathname).toBe("/settings");
  expect(page.url()).not.toContain("state");

  await visit(
    page,
    `/settings/lichess?code=liu_abc&state=${state}`,
    "Settings",
  );
  await expect(page.getByRole("alert")).toHaveCount(0);
  await visit(page, "/settings/lichess", "Settings");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(
    page.getByText(/Your Lichess account is verified\./),
  ).toBeVisible();
  expect(calls.filter((c) => c.key.endsWith("/verify/finish")).length).toBe(2);
  await expectNoViolations(page, violations);
});

test("the settings page opens every dialog, downloads the data and deletes the account under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signInLocally(page);
  let chesscom = {
    site: "chesscom",
    username: "rook_roller",
    last_synced_at: null,
    auto_sync_until: "2099-01-01T12:00:00Z" as string | null,
  };
  const lichess = {
    site: "lichess",
    username: "rook_roller_li",
    last_synced_at: null,
    auto_sync_until: "2020-01-01T12:00:00Z",
  };
  const calls = await answerApi(page, {
    "GET /chess-accounts": () => ({ data: [chesscom, lichess] }),
    "PUT /chess-accounts/chesscom/auto-sync": (body) => {
      const { on } = body as { on: boolean };
      chesscom = {
        ...chesscom,
        auto_sync_until: on ? "2099-01-01T12:00:00Z" : null,
      };
      return { data: chesscom };
    },
    "GET /goals": {
      data: [
        {
          site: "chesscom",
          time_class: "rapid",
          current_rating: 850,
          goal_rating: 1000,
        },
      ],
    },
    "GET /account/export": { data: { goals: [{ goal_rating: 1000 }] } },
    "DELETE /account": { data: null },
  });

  await visit(page, "/settings", "Settings");
  await expect(page.getByText("chess.com Rapid: 850 to 1000")).toBeVisible();

  const daily = page.getByRole("checkbox", {
    name: "Sync new games once a day on chess.com",
  });
  await expect(daily).toBeChecked();
  await expect(page.getByText("On until Jan 1, 2099")).toBeVisible();
  await expect(page.getByText("Ended on Jan 1, 2020")).toBeVisible();
  await expectReadable(page.getByRole("main"));
  await daily.uncheck();
  await expect(page.getByText("Saving...")).toBeHidden();
  await expect(daily).not.toBeChecked();
  await expect(page.getByText("On until Jan 1, 2099")).toBeHidden();
  await daily.check();
  await expect(page.getByText("On until Jan 1, 2099")).toBeVisible();
  expect(
    calls.filter((c) => c.key === "PUT /chess-accounts/chesscom/auto-sync"),
  ).toMatchObject([{ body: { on: false } }, { body: { on: true } }]);

  await page.getByRole("button", { name: "Unlink chess.com" }).click();
  const unlinkDialog = page.getByRole("dialog", { name: "Unlink chess.com?" });
  await expect(unlinkDialog).toBeVisible();
  await expect(
    unlinkDialog.getByRole("button", { name: "Cancel" }),
  ).toBeFocused();
  await expectReadable(unlinkDialog);
  await page.keyboard.press("Escape");
  await expect(unlinkDialog).toBeHidden();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download my data" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(
    /^chess-coach-export-\d{4}-\d{2}-\d{2}\.json$/,
  );

  await page.getByRole("button", { name: "Delete my account" }).click();
  const deleteDialog = page.getByRole("dialog", {
    name: "Delete your account?",
  });
  await expect(deleteDialog).toBeVisible();
  await expectReadable(deleteDialog);
  const confirm = deleteDialog.getByRole("button", {
    name: "Delete my account",
  });
  await expect(confirm).toBeDisabled();
  await deleteDialog.getByLabel("Type DELETE to confirm").fill("DELETE");
  await expect(confirm).toBeEnabled();
  await confirm.click();

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Game review for chess.com and Lichess",
  );
  await expect(
    page.getByText("Your account and data were deleted."),
  ).toBeVisible();
  expect(calls.map((call) => call.key)).toContain("DELETE /account");
  await expectNoViolations(page, violations);
});

test("dialogs keep a margin at the sides on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await signInLocally(page);
  await answerApi(page, {
    "GET /chess-accounts": {
      data: [
        { site: "chesscom", username: "rook_roller", last_synced_at: null },
      ],
    },
    "GET /goals": { data: [] },
  });
  await page.goto("/settings");

  for (const [button, title] of [
    ["Unlink chess.com", "Unlink chess.com?"],
    ["Delete my account", "Delete your account?"],
  ]) {
    await page.getByRole("button", { name: button }).click();
    const dialog = page.getByRole("dialog", { name: title });
    await expect(dialog).toBeVisible();
    const box = await dialog.boundingBox();
    expect(box?.x).toBeGreaterThanOrEqual(16);
    expect(375 - ((box?.x ?? 0) + (box?.width ?? 0))).toBeGreaterThanOrEqual(
      16,
    );
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
  }
});

test("the page declares an icon that loads", async ({ page }) => {
  const violations = await watchForViolations(page);

  await page.goto("/");

  const icon = page.locator('link[rel="icon"]');
  await expect(icon).toHaveAttribute("href", /\.svg$/);
  const href = (await icon.getAttribute("href")) ?? "";
  const response = await page.request.get(new URL(href, page.url()).href);
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toContain("image/svg+xml");
  await expectNoViolations(page, violations);
});

const account = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: new Date(Date.now() - 2 * 60_000).toISOString(),
};
const goal = {
  site: "chesscom",
  time_class: "rapid",
  current_rating: 850,
  goal_rating: 1000,
};

function game(n: number, overrides: Record<string, unknown> = {}) {
  return {
    id: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
    site: "chesscom",
    external_id: `live-${n}`,
    played_at: `2026-12-0${n}T12:00:00Z`,
    time_class: "rapid",
    user_color: "white",
    result: "win",
    user_rating: 850,
    opponent_rating: 872,
    analysis_status: "none",
    analysis_error: null,
    counts: null,
    opening: null,
    ...overrides,
  };
}

const firstPage = [
  game(7, {
    analysis_status: "done",
    counts: { inaccuracy: 1, mistake: 2, blunder: 1 },
  }),
  game(6, { analysis_status: "running", result: "loss" }),
  game(5, { analysis_status: "queued", result: "draw" }),
  game(4, {
    analysis_status: "failed",
    analysis_error: "engine_failed",
    time_class: "blitz",
  }),
  game(3),
];
const secondPage = [
  game(2, {
    analysis_status: "done",
    counts: { inaccuracy: 0, mistake: 0, blunder: 0 },
  }),
];

test("the game list shows every review state, the daily limit, a second page and a game page under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signInLocally(page);
  const calls = await answerApi(page, {
    "GET /chess-accounts": { data: [account] },
    "GET /goals": { data: [goal] },
    "GET /syncs/latest": {
      data: { ...sync, status: "done", imported_count: 6, skipped_count: 2 },
    },
    "GET /games": (_body, _token, url) =>
      url.searchParams.get("page") === "2"
        ? { data: secondPage, meta: gamesMeta({ limit: 5, page: 2, total: 6 }) }
        : {
            data: firstPage,
            meta: gamesMeta({ limit: 5, total: 6, reviewing: 2 }),
          },
    [`POST /games/${firstPage[4].id}/analysis`]: {
      status: 429,
      data: null,
      error: "daily_review_limit_reached",
    },
  });

  await visit(page, "/games", "Your games");
  await expect(page.getByText("Imported 2 min ago")).toBeVisible();
  await expect(
    page.getByText(
      "Imported your newest 6 games. 2 games are being reviewed. 2 skipped:",
    ),
  ).toBeVisible();
  await expect(
    page
      .getByRole("list", { name: "Review goals", exact: true })
      .getByRole("listitem"),
  ).toHaveText([/^chess\.com Rapid\s*850 to 1000/]);
  const rows = page.getByRole("region", { name: "Games", exact: true });
  for (const text of [
    "?!1 inaccuracy, ?2 mistakes, ??1 blunder",
    "Reviewing…",
    "Waiting for review",
    "Review failed.",
    "The review engine stopped partway. Try again.",
    "Not reviewed",
  ]) {
    await expect(rows.getByText(text)).toBeVisible();
  }

  await page.getByRole("button", { name: /^Review:/ }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Reviews start again tomorrow (UTC)." }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /^Try again:/ }),
  ).toBeDisabled();
  await expect(page.getByRole("button", { name: /^Review:/ })).toBeDisabled();
  await expectReadable(page.locator("body"));

  await page.getByRole("link", { name: "Go to next page" }).click();
  await expect(page.getByText("No mistakes")).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Go to next page" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    calls.filter((call) => call.key === "GET /games").length,
  ).toBeGreaterThan(1);
  await page.getByRole("link", { name: "Go to previous page" }).click();

  await page.getByRole("link", { name: /^Draw as White/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Game review",
  );
  expect(new URL(page.url()).pathname).toBe(`/games/${firstPage[2].id}`);
  await expectNoViolations(page, violations);
});

test("the game list with no account and with an import in progress loads under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signInLocally(page);
  let linked: unknown[] = [];
  await answerApi(page, {
    "GET /chess-accounts": () => ({ data: linked }),
    "GET /goals": { data: [] },
    "GET /syncs/latest": {
      data: {
        ...sync,
        status: "running",
        imported_count: 34,
        skipped_count: 6,
      },
    },
    "GET /games": { data: [], meta: gamesMeta() },
    "PUT /chess-accounts/chesscom": () => {
      linked = [account];
      return { data: account };
    },
    "POST /syncs": { status: 202, data: sync },
  });

  await visit(page, "/games", "Your games");
  await expect(
    page.getByText("Link your chess.com or Lichess account to see your games."),
  ).toBeVisible();
  await expect(page.getByText("No goal set.")).toBeVisible();
  await page.getByLabel("Username").fill("Rook_Roller");
  await page.getByRole("button", { name: "Link and import" }).click();

  await expect(
    page.getByText(
      "Importing... 34 games so far. 6 skipped: no rating or not standard chess.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sync chess.com" }),
  ).toBeDisabled();
  await expect(page.getByText("No games yet.")).toBeVisible();
  await expectReadable(page.locator("body"));
  await expectNoViolations(page, violations);
});

test("the game list says what to do when its data cannot load, under the content security policy", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signInLocally(page);
  await answerApi(page, {
    "GET /chess-accounts": {
      status: 503,
      data: null,
      error: "service_unavailable",
    },
  });

  await visit(page, "/games", "Your games");

  await expect(page.getByRole("alert")).toContainText(
    "The service is unavailable.",
  );
  await expect(page.getByRole("alert")).toContainText("Request ID: req-e2e");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expectReadable(page.locator("body"));
  await expectNoViolations(page, violations);
});

const goalOf = (token: string | undefined) => ({
  site: "chesscom",
  time_class: "rapid",
  current_rating: token === "access-b" ? 1500 : 850,
  goal_rating: token === "access-b" ? 2000 : 1000,
});

test("a tab ends on the new user's data and nothing of the old one when another tab replaces the stored session", async ({
  context,
}) => {
  const violations: string[] = [];
  const first = await context.newPage();
  const second = await context.newPage();
  await watchForViolations(first, violations);
  await watchForViolations(second, violations);
  await padBeforeSessionWrites(second);
  const answers = {
    "GET /chess-accounts": { data: [] },
    "GET /goals": (_body: unknown, token: string | undefined) => ({
      data: [goalOf(token)],
    }),
  };
  const firstCalls = await answerApi(first, answers);
  await answerApi(second, answers);
  await answerSignIn(second, aSession("user-b", "b@example.com", "access-b"));
  await second.goto("/sign-in");
  await first.addInitScript(
    ([key, session]) => localStorage.setItem(key, session),
    [
      SESSION_KEY,
      JSON.stringify(aSession("user-a", "a@example.com", "access-a")),
    ],
  );
  await first.goto("/settings");
  await expect(first.getByText("chess.com Rapid: 850 to 1000")).toBeVisible();
  const before = firstCalls.length;

  await second.getByLabel("Email").fill("b@example.com");
  await second.getByLabel("Password").fill("a long enough password");
  await second.getByRole("button", { name: "Sign in" }).click();

  await expect(first.getByText("chess.com Rapid: 1500 to 2000")).toBeVisible();
  await expect(first.getByText("chess.com Rapid: 850 to 1000")).toHaveCount(0);
  const stored = await first.evaluate(
    (key) => localStorage.getItem(key),
    SESSION_KEY,
  );
  expect(
    (JSON.parse(stored ?? "null") as { user: { id: string } }).user.id,
  ).toBe("user-b");
  const tokens = firstCalls.slice(before).map((call) => call.token);
  expect(tokens.length).toBeGreaterThan(0);
  expect(new Set(tokens)).toEqual(new Set(["access-b"]));
  await expectNoViolations(first, violations);
});
