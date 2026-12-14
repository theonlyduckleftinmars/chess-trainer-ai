import { focusManager, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { currentUserId, watchSession } from "@/auth/session";
import { createQueryClient } from "@/lib/queryClient";
import { createAppRouter } from "@/router";
import {
  aGame,
  aGoal,
  aSync,
  chesscomAccount,
  failure,
  fakeServer,
  page,
  reply,
} from "@/test/fakeServer";
import { click, clickLink, type } from "@/test/helpers";
import { otherTab } from "@/test/otherTab";
import { secondTab } from "@/test/secondTab";
import { reviewedGame } from "@/test/reviewedGame";

vi.unmock("@/auth/client");

const mainKey = "supabase.auth.token";
const goalOfA = aGoal({ current_rating: 850, goal_rating: 1000 });
const goalOfB = aGoal({ current_rating: 1500, goal_rating: 2000 });

function authSession(userId: string, accessToken: string, email: string) {
  return {
    access_token: accessToken,
    refresh_token: `refresh-${accessToken}`,
    token_type: "bearer",
    expires_in: 3600,
    user: {
      id: userId,
      email,
      aud: "authenticated",
      app_metadata: {},
      user_metadata: {},
    },
  };
}

function authReply(body: object) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

function storeSession(userId: string, accessToken: string, email: string) {
  localStorage.setItem(
    mainKey,
    JSON.stringify({
      ...authSession(userId, accessToken, email),
      expires_at: Math.floor(Date.now() / 1000) + 3600,
    }),
  );
}

function bearer(headers: Headers) {
  return headers.get("authorization");
}

type Handlers = Parameters<typeof fakeServer>[0];

function backend(extra: Handlers = {}) {
  return fakeServer({
    "POST /auth/v1/token": () =>
      authReply(authSession("user-b", "access-b", "b@example.com")),
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
    "GET /goals": (call) =>
      reply(bearer(call.headers) === "Bearer access-b" ? [goalOfB] : [goalOfA]),
    "GET /chess-accounts": () => reply([]),
    "GET /syncs/latest": () => reply(null),
    "PUT /goals/chesscom/rapid": (call) =>
      reply({ ...goalOfA, ...(call.body as object) }),
    "DELETE /account": () => reply(null),
    ...extra,
  });
}

async function openAs(path: string) {
  storeSession("user-a", "access-a", "a@example.com");
  const queryClient = createQueryClient();
  await watchSession(queryClient);
  window.history.pushState(null, "", path);
  const router = createAppRouter(queryClient);
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 1 });
  return router;
}

async function aDifferentAccountSignsInInTheSecondTab() {
  const tab = await secondTab();
  await tab.signInWithPassword({
    email: "b@example.com",
    password: "placeholder",
  });
}

function theSecondTabSwitchesWithoutTellingUs() {
  storeSession("user-b", "access-b", "b@example.com");
}

function puts(server: ReturnType<typeof backend>) {
  return server
    .keys()
    .filter((key) => /^(PUT|POST|DELETE) \/(?!auth)/.test(key));
}

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.restoreAllMocks();
});

const gameOfA = aGame({ user_rating: 850, opponent_rating: 872 });
const secondGameOfA = aGame({
  user_rating: 851,
  opponent_rating: 873,
  played_at: "2026-12-06T12:00:00Z",
});
const gameOfB = aGame({
  time_class: "blitz",
  user_rating: 1500,
  opponent_rating: 1488,
});
const textOfA = "Won as White, Rapid, 850 vs 872, Dec 7";
const secondTextOfA = "Won as White, Rapid, 851 vs 873, Dec 6";
const textOfB = "Won as White, Blitz, 1500 vs 1488, Dec 7";

function gamesBackend(extra: Handlers = {}) {
  return backend({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /games": (call) => {
      if (bearer(call.headers) === "Bearer access-b") return page([gameOfB]);
      return call.url.searchParams.get("page") === "2"
        ? page([secondGameOfA], { page: 2, total: 8 })
        : page([gameOfA], { total: 8 });
    },
    ...extra,
  });
}

test("the games of one account are gone, with the page opened, when another tab signs in as someone else", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const server = gamesBackend({
    "GET /games": async (call) => {
      if (bearer(call.headers) === "Bearer access-b") {
        await held;
        return page([gameOfB]);
      }
      return call.url.searchParams.get("page") === "2"
        ? page([secondGameOfA], { page: 2, total: 8 })
        : page([gameOfA], { total: 8 });
    },
  });
  await openAs("/games");
  await screen.findByText(textOfA);
  clickLink("Go to next page");
  await screen.findByText(secondTextOfA);

  await aDifferentAccountSignsInInTheSecondTab();

  await waitFor(() => expect(screen.queryByText(secondTextOfA)).toBeNull());
  release();
  await screen.findByText(textOfB);
  expect(screen.queryByText(textOfA)).toBeNull();
  expect(screen.queryByText(secondTextOfA)).toBeNull();
  const asked = server.calls
    .filter((call) => call.key === "GET /games")
    .map((call) => [bearer(call.headers), call.url.searchParams.get("page")]);
  expect(asked).toEqual([
    ["Bearer access-a", "1"],
    ["Bearer access-a", "2"],
    ["Bearer access-b", "2"],
  ]);
  expect(puts(server)).toEqual([]);
});

test("a reread of the page of one account goes no further when another tab signs in as someone else", async () => {
  let rereads = 0;
  const held = gate();
  const server = gamesBackend({
    "GET /games": async (call) => {
      if (bearer(call.headers) === "Bearer access-b") return page([gameOfB]);
      if (call.url.searchParams.get("page") !== "2") {
        return page([gameOfA], { total: 8 });
      }
      rereads += 1;
      if (rereads === 2) await held.opened;
      return page([secondGameOfA], { page: 2, total: 8 });
    },
  });
  await openAs("/games");
  await screen.findByText(textOfA);
  clickLink("Go to next page");
  await screen.findByText(secondTextOfA);
  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));
  await waitFor(() => expect(rereads).toBe(2));

  await aDifferentAccountSignsInInTheSecondTab();
  await screen.findByText(textOfB);
  held.open();
  await settle();

  const asked = server.calls
    .filter((call) => call.key === "GET /games")
    .map((call) => [bearer(call.headers), call.url.searchParams.get("page")]);
  expect(asked).toEqual([
    ["Bearer access-a", "1"],
    ["Bearer access-a", "2"],
    ["Bearer access-a", "2"],
    ["Bearer access-b", "2"],
  ]);
});

test("a review is not started for another account when the switch has not reached this tab", async () => {
  const server = gamesBackend({
    [`POST /games/${gameOfA.id}/analysis`]: () =>
      reply({ id: gameOfA.id, analysis_status: "queued" }, 202),
  });
  await openAs("/games");
  await screen.findByText(textOfA);
  theSecondTabSwitchesWithoutTellingUs();

  click(`Review: ${textOfA}`);

  await screen.findByText(textOfB);
  expect(screen.queryByText(textOfA)).toBeNull();
  expect(puts(server)).toEqual([]);
});

test("the next page of one account is not asked for as another when the switch has not reached this tab", async () => {
  const server = gamesBackend();
  await openAs("/games");
  await screen.findByText(textOfA);
  theSecondTabSwitchesWithoutTellingUs();

  clickLink("Go to next page");

  await screen.findByText(textOfB);
  expect(screen.queryByText(textOfA)).toBeNull();
  const asked = server.calls
    .filter(
      (call) =>
        call.key === "GET /games" && bearer(call.headers) === "Bearer access-b",
    )
    .map((call) => call.url.searchParams.get("page"));
  expect(asked).toEqual(["2"]);
});

test("a goal typed for one account is gone, with its data, when another tab signs in as someone else", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const server = backend({
    "GET /goals": async (call) => {
      if (bearer(call.headers) !== "Bearer access-b") return reply([goalOfA]);
      await held;
      return reply([goalOfB]);
    },
  });
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  type("Rating now", "850");
  type("Goal rating", "1900");

  await aDifferentAccountSignsInInTheSecondTab();

  await waitFor(() =>
    expect(screen.queryByText("chess.com Rapid: 850 to 1000")).toBeNull(),
  );
  expect(screen.getAllByText("Loading...").length).toBeGreaterThan(0);
  expect((screen.getByLabelText("Goal rating") as HTMLInputElement).value).toBe(
    "",
  );
  release();
  await screen.findByText("chess.com Rapid: 1500 to 2000");
  expect((screen.getByLabelText("Rating now") as HTMLInputElement).value).toBe(
    "",
  );
  click("Save goal");
  await screen.findAllByText("Enter a rating from 100 to 3500.");
  expect(puts(server)).toEqual([]);
  const tokens = server.calls
    .filter((call) => call.key === "GET /goals")
    .map((call) => bearer(call.headers));
  expect(tokens).toEqual(["Bearer access-a", "Bearer access-b"]);
});

test("a goal typed for one account is not sent for another when the switch has not reached this tab", async () => {
  const server = backend();
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  type("Rating now", "850");
  type("Goal rating", "1900");
  theSecondTabSwitchesWithoutTellingUs();

  click("Save goal");

  await screen.findByText("chess.com Rapid: 1500 to 2000");
  expect(puts(server)).toEqual([]);
  expect(
    server.calls
      .filter((call) => bearer(call.headers) === "Bearer access-b")
      .map((call) => call.key)
      .sort(),
  ).toEqual(["GET /chess-accounts", "GET /goals"]);
  expect((screen.getByLabelText("Goal rating") as HTMLInputElement).value).toBe(
    "",
  );
});

test("a delete confirmation typed for one account closes when another tab signs in as someone else", async () => {
  const server = backend();
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  click("Delete my account");
  type("Type DELETE to confirm", "DELETE");
  expect(screen.getByRole("dialog")).toBeDefined();

  await aDifferentAccountSignsInInTheSecondTab();

  await screen.findByText("chess.com Rapid: 1500 to 2000");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(puts(server)).toEqual([]);
  click("Delete my account");
  expect(
    (screen.getByLabelText("Type DELETE to confirm") as HTMLInputElement).value,
  ).toBe("");
});

test("a delete confirmation is not sent for another account when the switch has not reached this tab", async () => {
  const server = backend();
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  click("Delete my account");
  type("Type DELETE to confirm", "DELETE");
  theSecondTabSwitchesWithoutTellingUs();

  fireEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", {
      name: "Delete my account",
    }),
  );

  await screen.findByText("chess.com Rapid: 1500 to 2000");
  expect(server.keys()).not.toContain("DELETE /account");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("a username typed on the welcome page for one account is not linked to another", async () => {
  const server = backend({
    "GET /chess-accounts": (call) =>
      reply(
        bearer(call.headers) === "Bearer access-b"
          ? [{ site: "lichess", username: "bee", last_synced_at: null }]
          : [],
      ),
    "GET /syncs/latest": () =>
      reply(aSync({ site: "lichess", status: "done", imported_count: 4 })),
  });
  await openAs("/welcome");
  await screen.findByRole("heading", { name: "Step 1 of 3: Link your games" });
  type("Username", "alice");

  await aDifferentAccountSignsInInTheSecondTab();

  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });
  await screen.findByText("Imported 4 games from bee on Lichess.");
  expect(puts(server)).toEqual([]);
  expect(screen.queryByDisplayValue("alice")).toBeNull();
});

test("another tab signing out replaces the page at once and offers to sign in again", async () => {
  backend();
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  const tab = await secondTab();

  await tab.signOut({ scope: "local" });

  await screen.findByRole("heading", { level: 1, name: "You are signed out" });
  expect(screen.queryByText("chess.com Rapid: 850 to 1000")).toBeNull();
  expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
  expect(
    screen
      .getByRole("link", { name: "Sign in again to continue" })
      .getAttribute("href"),
  ).toBe("/sign-in?redirect=%2Fsettings");
});

test("signing out here leaves the page at once even when the Auth server never answers", async () => {
  const server = backend({
    "POST /auth/v1/logout": () => new Promise<Response>(() => undefined),
  });
  const router = await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");

  click("Sign out");

  await screen.findByRole("heading", {
    level: 1,
    name: "Game review for chess.com and Lichess",
  });
  expect(router.state.location.pathname).toBe("/");
  expect(screen.queryByText("chess.com Rapid: 850 to 1000")).toBeNull();
  expect(
    within(screen.getByRole("banner")).getByRole("link", { name: "Sign in" }),
  ).toBeDefined();
  expect(server.keys()).toContain("POST /auth/v1/logout");
  expect(localStorage.getItem(mainKey)).toBeNull();
});

test("a 401 that no refresh can fix signs this device out for good", async () => {
  backend({
    "GET /goals": () => failure(401, "unauthorized"),
    "POST /auth/v1/token": () =>
      new Response(JSON.stringify({ error_code: "refresh_token_not_found" }), {
        status: 400,
        headers: { "Content-Type": "application/json" },
      }),
  });

  await openAs("/settings");

  await screen.findByRole("heading", { level: 1, name: "You are signed out" });
  await waitFor(() => expect(localStorage.getItem(mainKey)).toBeNull());
});

function apiCallsSince(server: ReturnType<typeof backend>, count: number) {
  return server.calls
    .slice(count)
    .filter((call) => !call.url.pathname.startsWith("/auth"));
}

function nobodyIsShownYet() {
  return vi.waitFor(() => expect(currentUserId()).toBeUndefined());
}

function aMomentPasses() {
  return act(() => new Promise((resolve) => setTimeout(resolve, 50)));
}

async function signInAsBInATabWhoseStorageIsBehind() {
  const tab = otherTab();
  await tab.client.signInWithPassword({
    email: "b@example.com",
    password: "placeholder",
  });
  return tab;
}

test("a switch that reaches this tab before its stored session shows nothing of the old account and ends on the new one", async () => {
  const server = backend();
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  const before = server.calls.length;

  const tab = await signInAsBInATabWhoseStorageIsBehind();

  await nobodyIsShownYet();
  expect(screen.queryByText("chess.com Rapid: 850 to 1000")).toBeNull();
  expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
  expect(screen.getByRole("button", { name: "Reload the page" })).toBeDefined();
  expect(apiCallsSince(server, before)).toEqual([]);
  tab.storageCatchesUp();

  await screen.findByText("chess.com Rapid: 1500 to 2000");
  expect(screen.queryByText("chess.com Rapid: 850 to 1000")).toBeNull();
  const tokens = apiCallsSince(server, before).map((call) =>
    bearer(call.headers),
  );
  expect(tokens.length).toBeGreaterThan(0);
  expect(new Set(tokens)).toEqual(new Set(["Bearer access-b"]));
  expect(currentUserId()).toBe("user-b");
});

test("signing in from another tab while signed out loads the new account once its stored session can be read", async () => {
  const server = backend();
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  const tab = otherTab();
  await tab.client.signOut({ scope: "local" });
  tab.storageCatchesUp();
  await screen.findByRole("heading", { level: 1, name: "You are signed out" });
  const before = server.calls.length;

  await tab.client.signInWithPassword({
    email: "b@example.com",
    password: "placeholder",
  });

  await nobodyIsShownYet();
  expect(screen.queryByText("You are signed out")).toBeNull();
  expect(apiCallsSince(server, before)).toEqual([]);
  tab.storageCatchesUp();

  await screen.findByText("chess.com Rapid: 1500 to 2000");
  const tokens = apiCallsSince(server, before).map((call) =>
    bearer(call.headers),
  );
  expect(new Set(tokens)).toEqual(new Set(["Bearer access-b"]));
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a sign-out that reaches this tab before its stored session leaves the page at once and ends signed out", async () => {
  const server = backend();
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  const before = server.calls.length;
  const tab = otherTab();

  await tab.client.signOut({ scope: "local" });

  await nobodyIsShownYet();
  expect(screen.queryByText("chess.com Rapid: 850 to 1000")).toBeNull();
  expect(screen.queryByText("You are signed out")).toBeNull();
  tab.storageCatchesUp();

  await screen.findByRole("heading", { level: 1, name: "You are signed out" });
  expect(apiCallsSince(server, before)).toEqual([]);
  expect(currentUserId()).toBeNull();
});

test("a storage event that still shows the old account does not bring it back", async () => {
  const server = backend();
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  const before = server.calls.length;
  const tab = await signInAsBInATabWhoseStorageIsBehind();
  await nobodyIsShownYet();

  window.dispatchEvent(new StorageEvent("storage", { key: mainKey }));

  await aMomentPasses();
  expect(currentUserId()).toBeUndefined();
  expect(screen.queryByText("chess.com Rapid: 850 to 1000")).toBeNull();
  expect(apiCallsSince(server, before)).toEqual([]);
  tab.storageCatchesUp();

  await screen.findByText("chess.com Rapid: 1500 to 2000");
  expect(currentUserId()).toBe("user-b");
});

test("a fast switch from A to B and back to A, whose storage writes land late, ends on A with nothing of B left", async () => {
  const answers = [
    authSession("user-b", "access-b", "b@example.com"),
    authSession("user-a", "access-a2", "a@example.com"),
  ];
  backend({ "POST /auth/v1/token": () => authReply(answers.shift() ?? {}) });
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  const tab = otherTab();

  await tab.client.signInWithPassword({
    email: "b@example.com",
    password: "placeholder",
  });
  await tab.client.signInWithPassword({
    email: "a@example.com",
    password: "placeholder",
  });
  tab.storageCatchesUp(1);
  tab.storageCatchesUp();
  await aMomentPasses();

  await screen.findByText("chess.com Rapid: 850 to 1000");
  expect(screen.queryByText("chess.com Rapid: 1500 to 2000")).toBeNull();
  expect(currentUserId()).toBe("user-a");
  expect(JSON.parse(localStorage.getItem(mainKey) ?? "{}").access_token).toBe(
    "access-a2",
  );
});

test("a switch whose message never arrives is picked up from the storage event alone", async () => {
  const server = backend();
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  const before = server.calls.length;

  theSecondTabSwitchesWithoutTellingUs();
  window.dispatchEvent(new StorageEvent("storage", { key: mainKey }));

  await screen.findByText("chess.com Rapid: 1500 to 2000");
  const tokens = apiCallsSince(server, before).map((call) =>
    bearer(call.headers),
  );
  expect(new Set(tokens)).toEqual(new Set(["Bearer access-b"]));
});

test("the password link goes to the account that is signed in now, not the one the page opened for", async () => {
  const server = backend({ "POST /auth/v1/recover": () => authReply({}) });
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  await aDifferentAccountSignsInInTheSecondTab();
  await screen.findByText("chess.com Rapid: 1500 to 2000");

  click("Email me a link to change my password");

  await screen.findByText("If that email has an account, we sent a link.");
  const sent = server.calls.filter(
    (call) => call.key === "POST /auth/v1/recover",
  );
  expect(sent.map((call) => call.body)).toMatchObject([
    { email: "b@example.com" },
  ]);
});

function gate() {
  let open = () => {};
  const opened = new Promise<void>((resolve) => (open = resolve));
  return { opened, open };
}

function settle() {
  return new Promise((resolve) => setTimeout(resolve, 200));
}

const aliceLinked = {
  site: "lichess",
  username: "alice",
  last_synced_at: null,
};

function bAlreadyLinkedLichess(extra: Handlers = {}) {
  return backend({
    "GET /chess-accounts": (call) =>
      reply(
        bearer(call.headers) === "Bearer access-b"
          ? [{ site: "lichess", username: "bee", last_synced_at: null }]
          : [],
      ),
    "GET /goals": () => reply([]),
    ...extra,
  });
}

async function linkAs(server: ReturnType<typeof backend>) {
  await openAs("/welcome");
  await screen.findByRole("heading", { name: "Step 1 of 3: Link your games" });
  fireEvent.click(screen.getByLabelText("Lichess"));
  type("Username", "alice");
  click("Link and import");
  await waitFor(() =>
    expect(server.count("PUT /chess-accounts/lichess")).toBe(1),
  );
}

test("a link started for one account starts no import for another who signs in while it runs", async () => {
  const answer = gate();
  const server = bAlreadyLinkedLichess({
    "PUT /chess-accounts/lichess": async () => {
      await answer.opened;
      return reply(aliceLinked);
    },
    "POST /syncs": () => reply(aSync({ site: "lichess" }), 202),
  });
  await linkAs(server);

  await aDifferentAccountSignsInInTheSecondTab();
  await screen.findByText("The import hasn't started.");
  answer.open();
  await settle();

  expect(puts(server)).toEqual(["PUT /chess-accounts/lichess"]);
  expect(screen.getByText("The import hasn't started.")).toBeDefined();
});

test("an import that one account's link started is not written into the page of another who took over before it was answered", async () => {
  const answer = gate();
  const server = bAlreadyLinkedLichess({
    "PUT /chess-accounts/lichess": () => reply(aliceLinked),
    "POST /syncs": async () => {
      await answer.opened;
      return reply(
        aSync({ site: "lichess", status: "running", imported_count: 77 }),
        202,
      );
    },
  });
  await linkAs(server);
  await waitFor(() => expect(server.count("POST /syncs")).toBe(1));

  await aDifferentAccountSignsInInTheSecondTab();
  await screen.findByText("The import hasn't started.");
  const before = server.count("GET /chess-accounts");
  answer.open();
  await settle();

  expect(screen.getByText("The import hasn't started.")).toBeDefined();
  expect(screen.queryByText(/77 games/)).toBeNull();
  expect(server.count("GET /chess-accounts")).toBe(before);
});

test("an account deleted for one user does not sign out another who took over before the answer", async () => {
  const answer = gate();
  const server = backend({
    "DELETE /account": async () => {
      await answer.opened;
      return reply(null);
    },
  });
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  click("Delete my account");
  type("Type DELETE to confirm", "DELETE");
  fireEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", {
      name: "Delete my account",
    }),
  );
  await waitFor(() => expect(server.count("DELETE /account")).toBe(1));

  await aDifferentAccountSignsInInTheSecondTab();
  await screen.findByText("chess.com Rapid: 1500 to 2000");
  answer.open();
  await settle();

  expect(currentUserId()).toBe("user-b");
  expect(localStorage.getItem(mainKey)).toContain("user-b");
  expect(server.count("POST /auth/v1/logout")).toBe(0);
  expect(screen.getByText("chess.com Rapid: 1500 to 2000")).toBeDefined();
  expect(window.location.pathname).toBe("/settings");
  expect(screen.queryByText("Your account and data were deleted.")).toBeNull();
});

test("a download started for one user saves no file once another took over before the data arrived", async () => {
  const answer = gate();
  const server = backend({
    "GET /account/export": async () => {
      await answer.opened;
      return reply({ goals: [{ goal_rating: 1000 }] });
    },
  });
  const createObjectURL = vi.fn(() => "blob:export");
  URL.createObjectURL = createObjectURL;
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  click("Download my data");
  await waitFor(() => expect(server.count("GET /account/export")).toBe(1));

  await aDifferentAccountSignsInInTheSecondTab();
  await screen.findByText("chess.com Rapid: 1500 to 2000");
  answer.open();
  await settle();

  expect(createObjectURL).not.toHaveBeenCalled();
  expect(screen.queryByText(/Download started/)).toBeNull();
});

test("a goal saved for one user is not followed by a refresh for another who took over before the answer", async () => {
  const answer = gate();
  const server = backend({
    "PUT /goals/chesscom/rapid": async () => {
      await answer.opened;
      return reply(goalOfA);
    },
  });
  await openAs("/settings");
  await screen.findByText("chess.com Rapid: 850 to 1000");
  type("Rating now", "850");
  type("Goal rating", "1000");
  click("Save goal");
  await waitFor(() =>
    expect(server.count("PUT /goals/chesscom/rapid")).toBe(1),
  );

  await aDifferentAccountSignsInInTheSecondTab();
  await screen.findByText("chess.com Rapid: 1500 to 2000");
  const before = server.count("GET /goals");
  answer.open();
  await settle();

  expect(server.count("GET /goals")).toBe(before);
  expect(screen.queryByText(/Saved the/)).toBeNull();
});

test("a Sync started for one account is not written into the page of another who took over before it was answered", async () => {
  const answer = gate();
  const server = gamesBackend({
    "POST /syncs": async () => {
      await answer.opened;
      return reply(aSync({ status: "running", imported_count: 77 }), 202);
    },
  });
  await openAs("/games");
  await screen.findByText(textOfA);
  click("Sync chess.com");
  await waitFor(() => expect(server.count("POST /syncs")).toBe(1));

  await aDifferentAccountSignsInInTheSecondTab();
  await screen.findByText(textOfB);
  const before = server.count("GET /chess-accounts");
  answer.open();
  await settle();

  expect(screen.queryByText(/77 games/)).toBeNull();
  expect(server.count("GET /chess-accounts")).toBe(before);
});

test("a review that fails for one account is not followed by a refresh for another who took over before the answer", async () => {
  const answer = gate();
  const server = gamesBackend({
    [`POST /games/${gameOfA.id}/analysis`]: async () => {
      await answer.opened;
      return failure(503, "service_unavailable");
    },
  });
  await openAs("/games");
  await screen.findByText(textOfA);
  click(`Review: ${textOfA}`);
  await waitFor(() =>
    expect(server.count(`POST /games/${gameOfA.id}/analysis`)).toBe(1),
  );

  await aDifferentAccountSignsInInTheSecondTab();
  await screen.findByText(textOfB);
  const before = server.count("GET /games");
  answer.open();
  await settle();

  expect(server.count("GET /games")).toBe(before);
});

const gameWithoutReview = {
  ...reviewedGame,
  analysis_status: "none",
  analysis_error: null,
  counts: null,
  win_chances: [],
  flagged: [],
};

const outdatedReview = {
  ...reviewedGame,
  review_outdated: true,
  human_rating: null,
};

function reviewBackendOfA(game: object, extra: Handlers = {}) {
  return backend({
    [`GET /games/${reviewedGame.id}`]: (call) =>
      bearer(call.headers) === "Bearer access-b"
        ? failure(404, "not_found")
        : reply(game),
    [`POST /games/${reviewedGame.id}/analysis`]: () =>
      reply({ id: reviewedGame.id, analysis_status: "queued" }, 202),
    ...extra,
  });
}

async function openReviewAs(path: string) {
  await import("@/review/ReviewPage");
  const router = await openAs(path);
  await screen.findByRole("img", { name: /^Chess board\./ });
  return router;
}

test("a game of one account is gone from the page, and the next account is told it is not found, when another tab signs in as someone else", async () => {
  const server = reviewBackendOfA({
    ...reviewedGame,
    human_rating: 1700,
    flagged: reviewedGame.flagged.map((mistake, index) =>
      index === 0
        ? {
            ...mistake,
            human_moves: [{ san: "O-O", uci: "e1g1", pct: 41 }],
          }
        : mistake,
    ),
  });
  await openReviewAs(`/games/${reviewedGame.id}`);
  expect(
    screen.getByRole("heading", { name: "Moves to look at" }),
  ).toBeDefined();
  expect(screen.getByText(/most often play/)).toBeDefined();

  await aDifferentAccountSignsInInTheSecondTab();

  await screen.findByRole("heading", { level: 1, name: "Game not found" });
  expect(screen.queryByRole("img")).toBeNull();
  expect(screen.queryByText(/Won as White/)).toBeNull();
  expect(
    screen.queryByRole("heading", { name: "Moves to look at" }),
  ).toBeNull();
  expect(screen.queryByRole("link", { name: /^View on/ })).toBeNull();
  expect(screen.queryByText(/Players near your goal/)).toBeNull();
  expect(screen.queryByText(/most often play/)).toBeNull();
  const asked = server.calls
    .filter((call) => call.key === `GET /games/${reviewedGame.id}`)
    .map((call) => bearer(call.headers));
  expect(asked).toEqual(["Bearer access-a", "Bearer access-b"]);
});

test.each([
  ["Review this game", gameWithoutReview],
  ["Review again", outdatedReview],
])(
  "a review asked for with %s is not started for another account when the switch has not reached this tab",
  async (button, game) => {
    const server = reviewBackendOfA(game);
    await openReviewAs(`/games/${reviewedGame.id}`);
    theSecondTabSwitchesWithoutTellingUs();

    click(button);

    await screen.findByRole("heading", { level: 1, name: "Game not found" });
    expect(screen.queryByRole("img")).toBeNull();
    expect(puts(server)).toEqual([]);
  },
);

test.each([
  ["Review this game", gameWithoutReview],
  [
    "Try again",
    { ...gameWithoutReview, analysis_status: "failed", analysis_error: "x" },
  ],
  ["Review again", outdatedReview],
])(
  "a review asked for with %s is not followed by a refresh for another who took over before the answer",
  async (button, game) => {
    const answer = gate();
    const key = `POST /games/${reviewedGame.id}/analysis`;
    const slow = reviewBackendOfA(game, {
      [key]: async () => {
        await answer.opened;
        return failure(503, "service_unavailable");
      },
    });
    await openReviewAs(`/games/${reviewedGame.id}`);
    click(button);
    await waitFor(() => expect(slow.count(key)).toBe(1));

    await aDifferentAccountSignsInInTheSecondTab();
    await screen.findByRole("heading", { level: 1, name: "Game not found" });
    const before = slow.count(`GET /games/${reviewedGame.id}`);
    answer.open();
    await settle();

    expect(slow.count(`GET /games/${reviewedGame.id}`)).toBe(before);
  },
);

function repertoireOf(opening: string) {
  return {
    untagged_games: 0,
    left_out: { white: 0, black: 0 },
    white: [
      {
        opening,
        games: 3,
        wins: 1,
        draws: 1,
        losses: 1,
        left_book_first: null,
        average_exit_ply: null,
      },
    ],
    black: [],
  };
}

test("the repertoire of one account is gone when another tab signs in as someone else, and the other account's is asked for with its own token", async () => {
  const server = backend({
    "GET /repertoire": (call) =>
      reply(
        repertoireOf(
          bearer(call.headers) === "Bearer access-b"
            ? "Queen's Gambit"
            : "Sicilian Defense",
        ),
      ),
  });
  await openAs("/repertoire?site=chesscom");
  await screen.findByRole("link", { name: "Sicilian Defense" });

  await aDifferentAccountSignsInInTheSecondTab();

  await screen.findByRole("link", { name: "Queen's Gambit" });
  expect(screen.queryByRole("link", { name: "Sicilian Defense" })).toBeNull();
  const asked = server.calls
    .filter((call) => call.key === "GET /repertoire")
    .map((call) => [bearer(call.headers), call.url.search]);
  expect(asked).toEqual([
    ["Bearer access-a", "?site=chesscom"],
    ["Bearer access-b", "?site=chesscom"],
  ]);
  expect(puts(server)).toEqual([]);
});

test("a filtered game list of one account is gone when another tab signs in as someone else, and the filter stays for the new account", async () => {
  const openingOfA = {
    eco: "B90",
    name: "Sicilian Defense: Najdorf Variation",
  };
  const openingOfB = { eco: "D06", name: "Queen's Gambit" };
  const server = gamesBackend({
    "GET /games": (call) =>
      page([
        bearer(call.headers) === "Bearer access-b"
          ? { ...gameOfB, opening: openingOfB }
          : { ...gameOfA, opening: openingOfA },
      ]),
  });
  await openAs("/games?opening=Sicilian+Defense&color=white");
  await screen.findByText("Filtered by: Sicilian Defense, playing White");
  await screen.findByText(openingOfA.name);

  await aDifferentAccountSignsInInTheSecondTab();

  await screen.findByText(openingOfB.name);
  expect(screen.queryByText(openingOfA.name)).toBeNull();
  expect(screen.queryByText(textOfA)).toBeNull();
  expect(
    screen.getByText("Filtered by: Queen's Gambit, playing White"),
  ).toBeDefined();
  const asked = server.calls
    .filter((call) => call.key === "GET /games")
    .map((call) => [bearer(call.headers), call.url.search]);
  expect(asked).toEqual([
    ["Bearer access-a", "?opening=Sicilian+Defense&color=white&page=1&limit=7"],
    ["Bearer access-b", "?opening=Sicilian+Defense&color=white&page=1&limit=7"],
  ]);
  expect(puts(server)).toEqual([]);
});
