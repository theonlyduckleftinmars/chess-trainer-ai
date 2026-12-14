import { expect, test, type Page } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { expectLittleShift } from "./layoutShift";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { expectFocusRing } from "./ringProbe";
import { answerAuth, seed, signInAs } from "./signedIn";

const TARGET = 44;
const STATE = "s".repeat(43);
const CODE = "liu_AbC123-xyz";
const VERIFIED_AT = "2026-12-11T10:00:00Z";
const START = "POST /chess-accounts/lichess/verify/start";
const FINISH = "POST /chess-accounts/lichess/verify/finish";
const EXPIRED =
  "That Lichess sign-in expired or wasn't recognised. Start again.";

const lichess = (verified: boolean) => ({
  site: "lichess",
  username: "rook_roller",
  last_synced_at: null,
  auto_sync_until: null,
  verified_at: verified ? VERIFIED_AT : null,
});
const goal = {
  site: "lichess",
  time_class: "rapid",
  current_rating: 850,
  goal_rating: 1000,
};
const chesscom = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: null,
  auto_sync_until: null,
  verified_at: null,
};

async function signedIn(page: Page, answers: Parameters<typeof answerApi>[1]) {
  const calls = await answerApi(page, {
    "GET /goals": { data: [goal] },
    "GET /syncs/latest": { data: null },
    "GET /games": { data: [], meta: gamesMeta({ total: 0 }) },
    ...answers,
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  return calls;
}

function fakeLichess(page: Page) {
  const visits: URL[] = [];
  return page
    .route("https://lichess.org/**", async (route) => {
      const asked = new URL(route.request().url());
      visits.push(asked);
      const back = new URL("/settings/lichess", page.url());
      back.searchParams.set("code", CODE);
      back.searchParams.set("state", asked.searchParams.get("state") ?? "");
      await route.fulfill({ status: 302, headers: { location: back.href } });
    })
    .then(() => visits);
}

function calledOnce(calls: { key: string }[], key: string) {
  return calls.filter((call) => call.key === key).length;
}

test("a Lichess account that is not verified says so and offers a 44 pixel Verify button, on a phone and a desktop", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signedIn(page, { "GET /chess-accounts": { data: [lichess(false)] } });

  for (const width of [375, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/settings");

    await expect(
      page.getByText("Not verified, so syncing is paused."),
    ).toBeVisible();
    const button = page.getByRole("button", { name: "Verify with Lichess" });
    const box = await button.boundingBox();
    expect(box?.height).toBeGreaterThanOrEqual(TARGET);
    await expectReadable(page.getByRole("main"));
    await expectFocusRing(page, button);
    await expectLittleShift(page);
  }
  await expectNoViolations(page, violations);
});

test("a verified Lichess account says Verified, and a chess.com account says nothing about it", async ({
  page,
}) => {
  await signedIn(page, {
    "GET /chess-accounts": { data: [chesscom, lichess(true)] },
  });

  await page.goto("/settings");

  await expect(page.getByText("Verified", { exact: true })).toHaveCount(1);
  await expect(page.getByText(/Not verified/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Verify/ })).toHaveCount(0);
  await expectReadable(page.getByRole("main"));
});

test("Verify with Lichess goes to Lichess, comes back, verifies once, and ends on Settings with the address clear", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  let verified = false;
  const calls = await signedIn(page, {
    "GET /chess-accounts": () => ({ data: [lichess(verified)] }),
    [START]: () => ({
      data: {
        authorize_url: `https://lichess.org/oauth?response_type=code&client_id=chess-coach&state=${STATE}`,
      },
    }),
    [FINISH]: () => {
      verified = true;
      return { data: lichess(true) };
    },
  });
  const lichessVisits = await fakeLichess(page);
  await page.goto("/settings");

  await page.getByRole("button", { name: "Verify with Lichess" }).click();

  await expect(page.getByText("Verified", { exact: true })).toBeVisible();
  await expect(
    page.getByText(/Your Lichess account is verified\./),
  ).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(new URL(page.url()).pathname).toBe("/settings");
  expect(page.url()).not.toContain("code");
  expect(page.url()).not.toContain("state");
  expect(lichessVisits).toHaveLength(1);
  expect(lichessVisits[0].searchParams.get("state")).toBe(STATE);
  expect(calledOnce(calls, START)).toBe(1);
  expect(calledOnce(calls, FINISH)).toBe(1);
  expect(calls.find((call) => call.key === FINISH)?.body).toEqual({
    code: CODE,
    state: STATE,
  });
  await page.goBack();
  expect(new URL(page.url()).pathname).not.toBe("/settings/lichess");
  await expectNoViolations(page, violations);
});

test("the callback page strips the pair from the address before it has an answer", async ({
  page,
}) => {
  let release!: () => void;
  const answer = new Promise<void>((done) => (release = done));
  await signedIn(page, {
    "GET /chess-accounts": { data: [lichess(false)] },
  });
  await page.route(
    "http://localhost:54398/chess-accounts/lichess/verify/finish",
    async (route) => {
      if (route.request().method() === "OPTIONS") return route.fallback();
      await answer;
      await route.fulfill({
        status: 200,
        headers: {
          "access-control-allow-origin":
            route.request().headers()["origin"] ?? "",
          "content-type": "application/json",
        },
        body: JSON.stringify({
          success: true,
          data: lichess(true),
          error: null,
        }),
      });
    },
  );

  await page.goto(`/settings/lichess?code=${CODE}&state=${STATE}`);

  await expect(
    page.getByRole("heading", {
      level: 1,
      name: "Verifying your Lichess account",
    }),
  ).toBeVisible();
  await expect.poll(() => new URL(page.url()).search).toBe("");
  expect(new URL(page.url()).pathname).toBe("/settings/lichess");
  release();
  await expect(
    page.getByRole("heading", { level: 1, name: "Settings" }),
  ).toBeVisible();
});

test("a state the API refuses ends on Settings with our message, and a replay of it says the same", async ({
  page,
}) => {
  const calls = await signedIn(page, {
    "GET /chess-accounts": { data: [lichess(false)] },
    [FINISH]: {
      status: 400,
      data: null,
      error: "lichess_state_invalid",
    },
  });

  await page.goto(`/settings/lichess?code=${CODE}&state=${STATE}`);

  await expect(page.getByRole("alert")).toContainText(EXPIRED);
  await expect(
    page.getByText("Not verified, so syncing is paused."),
  ).toBeVisible();
  await expect(page.getByText(/is verified/)).toHaveCount(0);
  await expectReadable(page.getByRole("main"));

  await page.goto(`/settings/lichess?code=${CODE}&state=${STATE}`);

  await expect(page.getByRole("alert")).toContainText(EXPIRED);
  expect(calledOnce(calls, FINISH)).toBe(2);
});

test("an account that is someone else's on Lichess says so in our words", async ({
  page,
}) => {
  await signedIn(page, {
    "GET /chess-accounts": { data: [lichess(false)] },
    [FINISH]: { status: 409, data: null, error: "lichess_account_mismatch" },
  });

  await page.goto(`/settings/lichess?code=${CODE}&state=${STATE}`);

  await expect(page.getByRole("alert")).toContainText(
    "You signed in to a different Lichess account than the one you linked.",
  );
});

for (const [name, query] of [
  ["no query", ""],
  ["no state", `?code=${CODE}`],
  ["a bad state", `?code=${CODE}&state=short`],
  [
    "a refusal from Lichess",
    `?error=access_denied&error_description=EVIL+WORDS&state=${STATE}`,
  ],
] as const) {
  test(`${name} on the callback page posts nothing, shows no query text and says to start again`, async ({
    page,
  }) => {
    const violations = await watchForViolations(page);
    const calls = await signedIn(page, {
      "GET /chess-accounts": { data: [lichess(false)] },
    });

    await page.goto(`/settings/lichess${query}`);

    await expect(page.getByRole("alert")).toContainText(EXPIRED);
    await expect(page.locator("body")).not.toContainText("EVIL");
    await expect(page.locator("body")).not.toContainText("access_denied");
    expect(page.url()).not.toContain("EVIL");
    expect(calledOnce(calls, FINISH)).toBe(0);
    await expectNoViolations(page, violations);
  });
}

test("a signed-out visit to the callback goes to sign-in with the query dropped", async ({
  page,
}) => {
  const calls = await answerApi(page, {});

  await page.goto(`/settings/lichess?code=${CODE}&state=${STATE}`);

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Sign in");
  const address = new URL(page.url());
  expect(address.pathname).toBe("/sign-in");
  expect(address.searchParams.get("redirect")).toBe("/settings");
  expect(address.href).not.toContain(CODE);
  expect(address.href).not.toContain(STATE);
  expect(calls).toEqual([]);
});

test("the game list asks an unverified Lichess account to verify instead of showing Sync, and keeps Sync for the rest", async ({
  page,
}) => {
  await signedIn(page, {
    "GET /chess-accounts": { data: [chesscom, lichess(false)] },
  });
  await page.setViewportSize({ width: 375, height: 800 });

  await page.goto("/games");

  const link = page.getByRole("link", { name: "Verify Lichess" });
  await expect(link).toHaveAttribute("href", "/settings");
  await expect(
    page.getByText("Not verified, so syncing is paused."),
  ).toBeVisible();
  expect((await link.boundingBox())?.height).toBeGreaterThanOrEqual(TARGET);
  await expect(page.getByRole("button", { name: "Sync Lichess" })).toHaveCount(
    0,
  );
  const sync = page.getByRole("button", { name: "Sync chess.com" });
  expect((await sync.boundingBox())?.height).toBeGreaterThanOrEqual(TARGET);
  await expectReadable(page.getByRole("main"));
  await expectFocusRing(page, link);
  await expectLittleShift(page);
});

test("the unverified row never scrolls the page sideways, from 320 pixels up", async ({
  page,
}) => {
  await signedIn(page, { "GET /chess-accounts": { data: [lichess(false)] } });

  for (const width of [320, 375, 430, 768]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/games");
    await expect(
      page.getByRole("link", { name: "Verify Lichess" }),
    ).toBeVisible();

    const wide = await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth,
    );
    expect(wide, `${width} px`).toBe(false);
  }
});

test("a verified Lichess account keeps its Sync button", async ({ page }) => {
  await signedIn(page, { "GET /chess-accounts": { data: [lichess(true)] } });

  await page.goto("/games");

  await expect(
    page.getByRole("button", { name: "Sync Lichess" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Verify Lichess" })).toHaveCount(
    0,
  );
});

test("a new Lichess link on the welcome page is not imported until it is verified", async ({
  page,
}) => {
  let linked: unknown[] = [];
  const calls = await signedIn(page, {
    "GET /goals": { data: [] },
    "GET /chess-accounts": () => ({ data: linked }),
    "PUT /chess-accounts/lichess": () => {
      linked = [lichess(false)];
      return { data: linked[0] };
    },
  });

  await page.goto("/welcome");
  await page.getByLabel("Lichess").check();
  await page.getByLabel("Username").fill("Rook_Roller");
  await page.getByRole("button", { name: "Link and import" }).click();

  await expect(
    page.getByText("Verify your Lichess account to start the import."),
  ).toBeVisible();
  const button = page.getByRole("button", { name: "Verify with Lichess" });
  expect((await button.boundingBox())?.height).toBeGreaterThanOrEqual(TARGET);
  await expectReadable(page.getByRole("main"));
  expect(calledOnce(calls, "POST /syncs")).toBe(0);
});

test("a Lichess account linked on the welcome page is verified, comes back to the welcome page and is imported only when started", async ({
  page,
}) => {
  let linked: unknown[] = [];
  const calls = await signedIn(page, {
    "GET /goals": { data: [] },
    "GET /chess-accounts": () => ({ data: linked }),
    "PUT /chess-accounts/lichess": () => {
      linked = [lichess(false)];
      return { data: linked[0] };
    },
    [START]: () => ({
      data: {
        authorize_url: `https://lichess.org/oauth?response_type=code&client_id=chess-coach&state=${STATE}`,
      },
    }),
    [FINISH]: () => {
      linked = [lichess(true)];
      return { data: linked[0] };
    },
    "POST /syncs": {
      status: 202,
      data: {
        id: "00000000-0000-4000-8000-0000000000ab",
        site: "lichess",
        status: "queued",
        imported_count: 0,
        skipped_count: 0,
        error_code: null,
      },
    },
  });
  await fakeLichess(page);
  await page.goto("/welcome");
  await page.getByLabel("Lichess").check();
  await page.getByLabel("Username").fill("Rook_Roller");
  await page.getByRole("button", { name: "Link and import" }).click();
  await expect(
    page.getByText("Verify your Lichess account to start the import."),
  ).toBeVisible();
  expect(calledOnce(calls, "POST /syncs")).toBe(0);

  await page.getByRole("button", { name: "Verify with Lichess" }).click();

  await expect(
    page.getByRole("heading", { level: 1, name: "Welcome" }),
  ).toBeVisible();
  expect(new URL(page.url()).pathname).toBe("/welcome");
  expect(page.url()).not.toContain("state");
  await expect(
    page.getByText("Your Lichess account is verified."),
  ).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(calledOnce(calls, "POST /syncs")).toBe(0);
  await page.getByRole("button", { name: "Start the import" }).click();

  await expect(
    page.getByText("Waiting to import rook_roller's games from Lichess."),
  ).toBeVisible();
  expect(calledOnce(calls, "POST /syncs")).toBe(1);
  await page.reload();
  await expect(page.getByText("Your Lichess account is verified.")).toHaveCount(
    0,
  );
});

test("a refused return with no goal saved yet ends on the welcome page with our words above the Verify button", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  await signedIn(page, {
    "GET /goals": { data: [] },
    "GET /chess-accounts": { data: [lichess(false)] },
    [FINISH]: { status: 409, data: null, error: "lichess_account_mismatch" },
  });

  await page.goto(`/settings/lichess?code=${CODE}&state=${STATE}`);

  await expect(
    page.getByRole("heading", { level: 1, name: "Welcome" }),
  ).toBeVisible();
  const alert = page.getByRole("alert");
  await expect(alert).toContainText(
    "You signed in to a different Lichess account than the one you linked.",
  );
  await expect(alert).toContainText("Request ID: req-e2e");
  const above = await alert.boundingBox();
  const button = await page
    .getByRole("button", { name: "Verify with Lichess" })
    .boundingBox();
  expect(above?.y).toBeLessThan(button?.y ?? 0);
  await expectReadable(page.getByRole("main"));
  await expectNoViolations(page, violations);
});

test("a reload of the return page while the verify is still running ends as success, with one post", async ({
  page,
}) => {
  let verified = false;
  let posts = 0;
  let arrived!: () => void;
  const reached = new Promise<void>((done) => (arrived = done));
  await signedIn(page, {
    "GET /chess-accounts": () => ({ data: [lichess(verified)] }),
  });
  await page.route(
    "http://localhost:54398/chess-accounts/lichess/verify/finish",
    async (route) => {
      if (route.request().method() === "OPTIONS") return route.fallback();
      posts += 1;
      verified = true;
      arrived();
      await new Promise<never>(() => undefined);
    },
  );

  await page.goto(`/settings/lichess?code=${CODE}&state=${STATE}`);
  await reached;
  await page.reload();

  await expect(
    page.getByRole("heading", { level: 1, name: "Settings" }),
  ).toBeVisible();
  await expect(page.getByText("Verified", { exact: true })).toBeVisible();
  await expect(
    page.getByText(/Your Lichess account is verified\./),
  ).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(posts).toBe(1);
  expect(new URL(page.url()).pathname).toBe("/settings");
  expect(page.url()).not.toContain("state");
});
