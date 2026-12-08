import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { GoTrueClient } from "@supabase/auth-js";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { watchSession } from "@/auth/session";
import { createQueryClient } from "@/lib/queryClient";
import { createAppRouter } from "@/router";
import { aGoal, aSync, failure, fakeServer, reply } from "@/test/fakeServer";
import { click, type } from "@/test/helpers";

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
  const router = createAppRouter();
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 1 });
  return router;
}

async function secondTab() {
  const tab = new GoTrueClient({
    url: "http://localhost:54321/auth/v1",
    headers: { apikey: "test-publishable-key" },
    detectSessionInUrl: false,
    flowType: "pkce",
  });
  await tab.getSession();
  return tab;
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
          ? [{ site: "lichess", username: "bee" }]
          : [],
      ),
    "GET /syncs/latest": () =>
      reply(aSync({ site: "lichess", status: "done", imported_count: 4 })),
  });
  await openAs("/welcome");
  await screen.findByRole("heading", { name: "Step 1 of 2: Link your games" });
  type("Username", "alice");

  await aDifferentAccountSignsInInTheSecondTab();

  await screen.findByRole("heading", { name: "Step 2 of 2: Set a goal" });
  await screen.findByText("Imported 4 games.");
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
    name: "Review your games against your own goal",
  });
  expect(router.state.location.pathname).toBe("/");
  expect(screen.queryByText("chess.com Rapid: 850 to 1000")).toBeNull();
  expect(screen.getByRole("link", { name: "Sign in" })).toBeDefined();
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
