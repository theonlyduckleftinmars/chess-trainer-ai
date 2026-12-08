import { screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { auth } from "@/auth/client";
import {
  click,
  networkFailure,
  renderAt,
  session,
  type,
  withSession,
} from "@/test/helpers";

function signInWillSucceed() {
  vi.mocked(auth.signInWithPassword).mockImplementation(async () => {
    withSession(session);
    return { data: { user: session.user, session }, error: null };
  });
}

async function signInFromRedirect(redirect: string) {
  signInWillSucceed();
  const router = await renderAt(
    `/sign-in?redirect=${encodeURIComponent(redirect)}`,
  );
  type("Email", "a@example.com");
  type("Password", "correct horse battery");
  click("Sign in");
  await waitFor(() =>
    expect(router.state.location.pathname).not.toBe("/sign-in"),
  );
  return router;
}

test("a signed-out visitor sees the landing page with its own title", async () => {
  const router = await renderAt("/");

  expect(router.state.location.pathname).toBe("/");
  expect(
    screen.getByRole("heading", {
      level: 1,
      name: "Review your games against your own goal",
    }),
  ).toBeDefined();
  expect(document.title).toBe("Chess Coach");
  expect(
    screen
      .getByRole("link", { name: "Create a free account" })
      .getAttribute("href"),
  ).toBe("/sign-up");
  expect(screen.getByRole("link", { name: "Sign in" })).toBeDefined();
});

test("focus moves to the heading and the title changes with the page", async () => {
  await renderAt("/sign-in");

  const heading = screen.getByRole("heading", { level: 1, name: "Sign in" });
  expect(document.activeElement).toBe(heading);
  expect(document.title).toBe("Sign in | Chess Coach");

  click("Sign in");
  await screen.findByText("Enter your password.");
  screen.getByRole("link", { name: "Create an account" }).click();

  const next = await screen.findByRole("heading", {
    name: "Create your account",
  });
  await waitFor(() => expect(document.activeElement).toBe(next));
  expect(document.title).toBe("Create your account | Chess Coach");
});

test.each(["/", "/sign-up", "/sign-in"])(
  "a signed-in visitor to %s goes to /games",
  async (path) => {
    const router = await renderAt(path, session);

    expect(router.state.location.pathname).toBe("/games");
    expect(
      screen.getByRole("heading", { level: 1, name: "Your games" }),
    ).toBeDefined();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
    expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
  },
);

test("a signed-in visitor can use /forgot-password", async () => {
  const router = await renderAt("/forgot-password", session);

  expect(router.state.location.pathname).toBe("/forgot-password");
  expect(
    screen.getByRole("heading", { level: 1, name: "Forgot your password?" }),
  ).toBeDefined();
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
});

test("sign-in returns to the page the visitor came from", async () => {
  const router = await signInFromRedirect("/games?tab=1");

  expect(router.state.location.pathname).toBe("/games");
  expect(window.location.search).toBe("?tab=1");
});

test("a signed-out visitor to /games is sent to sign-in with a return address", async () => {
  const router = await renderAt("/games");

  expect(router.state.location.pathname).toBe("/sign-in");
  expect(router.state.location.search).toEqual({ redirect: "/games" });
});

test.each([
  "//evil.example",
  "/\\evil.example",
  "https://evil.example",
  "/%2Fevil.example",
  "/\t/[",
  "/nowhere",
  "/auth/callback",
  "/auth/callback#type=recovery&token_hash=placeholder",
  "/auth/./callback",
])(
  "sign-in drops the return address %s and goes to /games",
  async (redirect) => {
    const router = await signInFromRedirect(redirect);

    expect(router.state.location.pathname).toBe("/games");
    expect(window.location.href).not.toContain("evil.example/");
  },
);

test("sign-in ignores a return address that is not text", async () => {
  const router = await renderAt("/sign-in?redirect=5");

  expect(router.state.location.pathname).toBe("/sign-in");
  expect(screen.getByRole("heading", { name: "Sign in" })).toBeDefined();
});

test("an unknown address shows Page not found with a link home", async () => {
  await renderAt("/nowhere");

  expect(
    screen.getByRole("heading", { level: 1, name: "Page not found" }),
  ).toBeDefined();
  expect(document.title).toBe("Page not found | Chess Coach");
  expect(
    screen
      .getByRole("link", { name: "Go to the home page" })
      .getAttribute("href"),
  ).toBe("/");
});

test("signing out ends the session on this device and returns to the landing page", async () => {
  vi.mocked(auth.signOut).mockImplementation(async () => {
    withSession(null);
    return { error: null };
  });
  const router = await renderAt("/games", session);

  click("Sign out");

  await screen.findByRole("heading", {
    name: "Review your games against your own goal",
  });
  expect(auth.signOut).toHaveBeenCalledWith({ scope: "local" });
  expect(router.state.location.pathname).toBe("/");
  expect(screen.getByRole("link", { name: "Sign in" })).toBeDefined();
});

test("signing out still leaves the page when the server cannot be reached", async () => {
  vi.mocked(auth.signOut).mockImplementation(async () => {
    withSession(null);
    return { error: networkFailure() };
  });
  const router = await renderAt("/games", session);

  click("Sign out");

  await screen.findByRole("heading", {
    name: "Review your games against your own goal",
  });
  expect(router.state.location.pathname).toBe("/");
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a sign-out that leaves the session stored says so and keeps the user on the page", async () => {
  vi.mocked(auth.signOut).mockRejectedValue(new TypeError("Failed to fetch"));
  const router = await renderAt("/games", session);

  click("Sign out");

  expect((await screen.findByRole("alert")).textContent).toContain(
    "Something went wrong",
  );
  expect(router.state.location.pathname).toBe("/games");
});

test("an unexpected failure shows a plain message, not the exception", async () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  vi.mocked(auth.getSession).mockRejectedValue(
    new Error("secret internal detail"),
  );
  window.history.pushState(null, "", "/");
  const { createAppRouter } = await import("@/router");
  const { RouterProvider } = await import("@tanstack/react-router");
  const { render } = await import("@testing-library/react");

  render(<RouterProvider router={createAppRouter()} />);

  await screen.findByRole("heading", { name: "Something went wrong" });
  expect(document.body.textContent).not.toContain("secret internal detail");
});
