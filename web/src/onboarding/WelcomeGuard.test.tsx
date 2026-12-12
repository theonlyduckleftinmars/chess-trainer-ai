import { act, screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import {
  aGoal,
  aSync,
  chesscomAccount,
  failure,
  fakeServer,
  page,
  reply,
} from "@/test/fakeServer";
import { click, getQueryClient, renderAt, session, type } from "@/test/helpers";

function server(accounts: unknown[], goals: unknown[]) {
  return fakeServer({
    "GET /chess-accounts": () => reply(accounts),
    "GET /goals": () => reply(goals),
    "GET /syncs/latest": () => reply(aSync({ status: "done" })),
    "GET /games": () => page([]),
  });
}

test("a user with an account and a goal is sent from /welcome to /games", async () => {
  server([chesscomAccount], [aGoal()]);

  const router = await renderAt("/welcome", session);

  await screen.findByRole("heading", { level: 1, name: "Your games" });
  expect(router.state.location.pathname).toBe("/games");
});

test.each([
  ["an account but no goal", [chesscomAccount], [], "Step 2 of 3: Set a goal"],
  ["a goal but no account", [], [aGoal()], "Step 1 of 3: Link your games"],
  ["neither", [], [], "Step 1 of 3: Link your games"],
])("a user with %s keeps /welcome", async (_name, accounts, goals, step) => {
  server(accounts, goals);

  const router = await renderAt("/welcome", session);

  await screen.findByRole("heading", { name: step });
  expect(router.state.location.pathname).toBe("/welcome");
});

test("a goals list that cannot be loaded does not lock the user out of /welcome", async () => {
  fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => failure(503, "service_unavailable"),
    "GET /syncs/latest": () => reply(aSync({ status: "done" })),
    "GET /games": () => page([]),
  });

  await renderAt("/welcome", session);

  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });
});

test("a refresh in the background does not send someone in the middle of step 2 away", async () => {
  let goals: unknown[] = [];
  const calls = fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply(goals),
    "GET /syncs/latest": () => reply(aSync({ status: "done" })),
    "GET /games": () => page([]),
  });
  const router = await renderAt("/welcome", session);
  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });
  goals = [aGoal()];
  calls.calls.length = 0;

  await act(() => getQueryClient().invalidateQueries());

  await waitFor(() => expect(calls.keys()).toContain("GET /chess-accounts"));
  expect(router.state.location.pathname).toBe("/welcome");
  expect(
    screen.getByRole("heading", { name: "Step 2 of 3: Set a goal" }),
  ).toBeDefined();
});

test("going Back to /welcome after saving the goal lands on /games again", async () => {
  let goals: unknown[] = [];
  fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply(goals),
    "GET /syncs/latest": () => reply(aSync({ status: "done" })),
    "GET /games": () => page([]),
    "PUT /goals/chesscom/rapid": (call) => {
      goals = [aGoal(call.body as Record<string, unknown>)];
      return reply(goals[0]);
    },
  });
  const router = await renderAt("/welcome", session);
  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });
  type("Rating now", "850");
  type("Goal rating", "1000");
  click("Save and see my games");
  await screen.findByRole("heading", { level: 1, name: "Your games" });

  act(() => router.history.back());

  await waitFor(() => expect(window.location.pathname).toBe("/games"));
  expect(router.state.location.pathname).toBe("/games");
  expect(screen.queryByRole("heading", { name: /Step . of 3/ })).toBeNull();
});
