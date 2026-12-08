import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { createAppRouter } from "@/router";

vi.unmock("@/auth/client");

const mainKey = "supabase.auth.token";

afterEach(() => {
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
  window.history.pushState(null, "", path);
  render(
    <QueryClientProvider client={new QueryClient()}>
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
