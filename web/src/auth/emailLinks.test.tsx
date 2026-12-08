import { GoTrueClient } from "@supabase/auth-js";
import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { auth } from "@/auth/client";
import { watchSession } from "@/auth/session";
import { createQueryClient } from "@/lib/queryClient";
import { createAppRouter } from "@/router";

vi.unmock("@/auth/client");

const mainKey = "supabase.auth.token";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.pushState(null, "", "/");
  localStorage.clear();
});

function sessionFor(id: string, email: string, accessToken: string) {
  return {
    access_token: accessToken,
    refresh_token: "refresh",
    token_type: "bearer",
    expires_in: 3600,
    user: {
      id,
      email,
      aud: "authenticated",
      app_metadata: {},
      user_metadata: {},
    },
  };
}

function json(status: number, body: object) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function serverAnswers(answers: Record<string, () => Response>) {
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    const answer = answers[`${init.method} ${new URL(url).pathname}`];
    return answer ? answer() : json(500, { msg: "unexpected request" });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function sent(fetchMock: ReturnType<typeof serverAnswers>) {
  return (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(
    ([url, init]) => `${init.method} ${new URL(url).pathname}`,
  );
}

async function open(path: string) {
  const queryClient = createQueryClient();
  await watchSession(queryClient);
  window.history.pushState(null, "", path);
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={createAppRouter()} />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 1 });
}

test("confirming a sign-up as someone else keeps this browser signed in as them", async () => {
  const mine = JSON.stringify({
    ...sessionFor("user-1", "me@example.com", "my-access"),
    expires_at: Math.floor(Date.now() / 1000) + 3600,
  });
  localStorage.setItem(mainKey, mine);
  const fetchMock = serverAnswers({
    "POST /auth/v1/verify": () =>
      json(200, sessionFor("user-2", "them@example.com", "their-access")),
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await open("/auth/callback#type=signup&token_hash=placeholder");
  expect(sent(fetchMock)).toEqual([]);

  fireEvent.click(screen.getByRole("button", { name: "Confirm my email" }));

  await screen.findByText("Your email is confirmed. Sign in to continue.");
  expect(sent(fetchMock)).toEqual([
    "POST /auth/v1/verify",
    "POST /auth/v1/logout",
  ]);
  expect(new URL(fetchMock.mock.calls[1][0]).search).toBe("?scope=local");
  expect(localStorage.getItem(mainKey)).toBe(mine);
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
});

test("a reset link signs in, shows the account's email and saves the new password", async () => {
  const fetchMock = serverAnswers({
    "POST /auth/v1/verify": () =>
      json(200, sessionFor("user-2", "them@example.com", "reset-access")),
    "PUT /auth/v1/user": () =>
      json(200, {
        id: "user-2",
        email: "them@example.com",
        aud: "authenticated",
        app_metadata: {},
        user_metadata: {},
      }),
  });
  await open("/auth/callback#type=recovery&token_hash=placeholder");

  fireEvent.click(
    screen.getByRole("button", { name: "Choose a new password" }),
  );

  await screen.findByRole("heading", { name: "Choose a new password" });
  expect(screen.getByText("them@example.com")).toBeDefined();
  expect(window.location.href).toBe("http://localhost:3000/reset-password");
  fireEvent.change(screen.getByLabelText("New password"), {
    target: { value: "correct horse battery" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save new password" }));

  await screen.findByText("Password changed");
  const [, put] = fetchMock.mock.calls[1] as unknown as [string, RequestInit];
  expect(new Headers(put.headers).get("authorization")).toBe(
    "Bearer reset-access",
  );
  expect(JSON.parse(put.body as string)).toMatchObject({
    password: "correct horse battery",
  });
  expect(window.location.href).toBe("http://localhost:3000/games");
  expect(JSON.parse(localStorage.getItem(mainKey) as string).user.id).toBe(
    "user-2",
  );
});

test("a reset link that was already used leaves nobody signed in", async () => {
  serverAnswers({
    "POST /auth/v1/verify": () =>
      json(403, {
        code: 403,
        error_code: "otp_expired",
        msg: "Email link is invalid or has expired",
      }),
  });
  await open("/auth/callback#type=recovery&token_hash=placeholder");

  fireEvent.click(
    screen.getByRole("button", { name: "Choose a new password" }),
  );

  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toBe(
      "This link has expired or was already used.",
    ),
  );
  expect(localStorage.length).toBe(0);
});

test("opening the reset page with an ordinary session says the link expired", async () => {
  localStorage.setItem(
    mainKey,
    JSON.stringify({
      ...sessionFor("user-1", "me@example.com", "my-access"),
      expires_at: Math.floor(Date.now() / 1000) + 3600,
    }),
  );
  serverAnswers({
    "PUT /auth/v1/user": () =>
      json(400, {
        code: 400,
        error_code: "current_password_required",
        msg: "Current password required",
      }),
  });
  await open("/reset-password");

  fireEvent.change(screen.getByLabelText("New password"), {
    target: { value: "correct horse battery" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save new password" }));

  await screen.findByText("This link has expired.");
  expect(
    screen.getByRole("link", { name: "Send a new link" }).getAttribute("href"),
  ).toBe("/forgot-password");
});

function storeSession(id: string, email: string, accessToken: string) {
  localStorage.setItem(
    mainKey,
    JSON.stringify({
      ...sessionFor(id, email, accessToken),
      expires_at: Math.floor(Date.now() / 1000) + 3600,
    }),
  );
}

function otherTab() {
  const waiting: (() => void)[] = [];
  function visibleLater(key: string, value: string | null) {
    waiting.push(() => {
      if (value === null) localStorage.removeItem(key);
      else localStorage.setItem(key, value);
      window.dispatchEvent(
        new StorageEvent("storage", {
          key,
          newValue: value,
          storageArea: localStorage,
        }),
      );
    });
  }
  const client = new GoTrueClient({
    url: "http://localhost:54321/auth/v1",
    headers: { apikey: "test-publishable-key" },
    detectSessionInUrl: false,
    flowType: "pkce",
    storage: {
      getItem: (key) => localStorage.getItem(key),
      setItem: (key, value) => visibleLater(key, value),
      removeItem: (key) => visibleLater(key, null),
    },
  });
  return {
    client,
    storageCatchesUp: () => waiting.splice(0).forEach((write) => write()),
  };
}

async function userTheReadStillFinds(reads: ReturnType<typeof readsOfSession>) {
  await vi.waitFor(() => expect(reads).toHaveBeenCalled());
  const { data } = await reads.mock.results[0].value;
  return data.session?.user.id;
}

function readsOfSession() {
  return vi.spyOn(auth, "getSession");
}

const savedUser = () =>
  json(200, {
    id: "user-2",
    email: "them@example.com",
    aud: "authenticated",
    app_metadata: {},
    user_metadata: {},
  });

function saves(fetchMock: ReturnType<typeof serverAnswers>) {
  return (fetchMock.mock.calls as unknown as [string, RequestInit][])
    .filter(([, init]) => init.method === "PUT")
    .map(([, init]) => new Headers(init.headers).get("authorization"));
}

function typePassword(value: string) {
  fireEvent.change(screen.getByLabelText("New password"), {
    target: { value },
  });
}

test("the reset page follows another tab that signs in as someone else", async () => {
  storeSession("user-1", "me@example.com", "my-access");
  const fetchMock = serverAnswers({
    "POST /auth/v1/verify": () =>
      json(200, sessionFor("user-2", "them@example.com", "their-access")),
    "PUT /auth/v1/user": savedUser,
  });
  await open("/reset-password");
  expect(screen.getByText("me@example.com")).toBeDefined();
  typePassword("typed for the first account");

  const reads = readsOfSession();
  const tab = otherTab();
  await tab.client.verifyOtp({ type: "recovery", token_hash: "placeholder" });
  expect(await userTheReadStillFinds(reads)).toBe("user-1");
  expect(screen.getByText("me@example.com")).toBeDefined();
  tab.storageCatchesUp();

  await screen.findByText("them@example.com");
  expect(screen.queryByText("me@example.com")).toBeNull();
  expect(
    (screen.getByLabelText("New password") as HTMLInputElement).value,
  ).toBe("");
  typePassword("correct horse battery");
  fireEvent.click(screen.getByRole("button", { name: "Save new password" }));
  await screen.findByText("Password changed");
  expect(saves(fetchMock)).toEqual(["Bearer their-access"]);
});

test("the reset page does not save for an account it no longer shows", async () => {
  storeSession("user-1", "me@example.com", "my-access");
  const fetchMock = serverAnswers({ "PUT /auth/v1/user": savedUser });
  await open("/reset-password");
  typePassword("typed for the first account");
  storeSession("user-2", "them@example.com", "their-access");

  fireEvent.click(screen.getByRole("button", { name: "Save new password" }));

  await screen.findByText("them@example.com");
  expect(screen.queryByText("me@example.com")).toBeNull();
  expect(saves(fetchMock)).toEqual([]);
  expect(
    (screen.getByLabelText("New password") as HTMLInputElement).value,
  ).toBe("");
});

test("the reset page sends a visitor who signed out in another tab to forgot-password", async () => {
  storeSession("user-1", "me@example.com", "my-access");
  const fetchMock = serverAnswers({
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await open("/reset-password");
  typePassword("typed for the first account");

  const reads = readsOfSession();
  const tab = otherTab();
  await tab.client.signOut({ scope: "local" });
  expect(await userTheReadStillFinds(reads)).toBe("user-1");
  expect(screen.getByLabelText("New password")).toBeDefined();
  tab.storageCatchesUp();

  await screen.findByRole("heading", { name: "Forgot your password?" });
  expect(window.location.pathname).toBe("/forgot-password");
  expect(saves(fetchMock)).toEqual([]);
});

test("the reset page keeps what was typed when the same user's session is refreshed", async () => {
  storeSession("user-1", "me@example.com", "my-access");
  serverAnswers({
    "POST /auth/v1/token": () =>
      json(200, sessionFor("user-1", "me@example.com", "refreshed-access")),
  });
  await open("/reset-password");
  typePassword("still typing");

  const tab = otherTab();
  await tab.client.refreshSession();
  tab.storageCatchesUp();
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 50));
  });

  expect(
    (screen.getByLabelText("New password") as HTMLInputElement).value,
  ).toBe("still typing");
  expect(screen.getByText("me@example.com")).toBeDefined();
});

test("the reset page ignores storage changes that are not the session", async () => {
  storeSession("user-1", "me@example.com", "my-access");
  serverAnswers({});
  await open("/reset-password");
  const reads = readsOfSession();

  window.dispatchEvent(
    new StorageEvent("storage", { key: "other", newValue: "1" }),
  );
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 50));
  });

  expect(reads).not.toHaveBeenCalled();
});

test("signing out from the top bar of the reset page ends on the landing page", async () => {
  storeSession("user-1", "me@example.com", "my-access");
  serverAnswers({
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await open("/reset-password");

  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

  await screen.findByRole("heading", {
    name: "Review your games against your own goal",
  });
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 100));
  });
  expect(window.location.pathname).toBe("/");
});
