import { screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { auth } from "@/auth/client";
import {
  aGoal,
  chesscomAccount,
  failure,
  fakeServer,
  reply,
} from "@/test/fakeServer";
import { click, renderAt, session, type, withSession } from "@/test/helpers";

type Handlers = Parameters<typeof fakeServer>[0];

async function signIn(path: string, handlers: Handlers) {
  const server = fakeServer(handlers);
  vi.mocked(auth.signInWithPassword).mockImplementation(async () => {
    withSession(session);
    return { data: { user: session.user, session }, error: null };
  });
  const router = await renderAt(path);
  type("Email", "a@example.com");
  type("Password", "correct horse battery");
  click("Sign in");
  await waitFor(() =>
    expect(router.state.location.pathname).not.toBe("/sign-in"),
  );
  return { router, server };
}

test("a user with no account and no goal goes to /welcome after signing in", async () => {
  const { router } = await signIn("/sign-in", {
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });

  await screen.findByRole("heading", { level: 1, name: "Welcome" });
  expect(router.state.location.pathname).toBe("/welcome");
});

test.each([
  ["an account", [chesscomAccount], []],
  ["a goal", [], [aGoal()]],
  ["both", [chesscomAccount], [aGoal()]],
])(
  "a user with %s goes to /games after signing in",
  async (_name, accounts, goals) => {
    const { router } = await signIn("/sign-in", {
      "GET /chess-accounts": () => reply(accounts),
      "GET /goals": () => reply(goals),
    });

    await screen.findByRole("heading", { level: 1, name: "Your games" });
    expect(router.state.location.pathname).toBe("/games");
  },
);

test("a user whose accounts cannot be checked goes to /games", async () => {
  const { router } = await signIn("/sign-in", {
    "GET /chess-accounts": () => failure(503, "service_unavailable"),
    "GET /goals": () => reply([]),
  });

  await screen.findByRole("heading", { level: 1, name: "Your games" });
  expect(router.state.location.pathname).toBe("/games");
});

test("a return address wins and nothing is asked of the API", async () => {
  const { router, server } = await signIn("/sign-in?redirect=%2Fsettings", {
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });

  await screen.findByRole("heading", { level: 1, name: "Settings" });
  expect(router.state.location.pathname).toBe("/settings");
  await waitFor(() =>
    expect(screen.queryAllByText("Loading...")).toHaveLength(0),
  );
  expect(server.count("GET /chess-accounts")).toBe(1);
});
