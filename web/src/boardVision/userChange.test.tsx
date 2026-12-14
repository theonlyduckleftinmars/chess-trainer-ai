import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { currentUserId, watchSession } from "@/auth/session";
import { createQueryClient } from "@/lib/queryClient";
import { createAppRouter } from "@/router";
import { boardVisionStore, savedFrom } from "@/test/boardVisionStore";
import { failure, fakeServer, reply } from "@/test/fakeServer";
import { secondTab } from "@/test/secondTab";
import { progressWith, squares } from "@/test/boardVisionProgress";
import { PROGRESS_KEY } from "./saved";
import { flushUnsaved, recordAnswer, UNSAVED_KEY } from "./saving";
import { dayNumber } from "./mastery";

vi.unmock("@/auth/client");

const mainKey = "supabase.auth.token";
const POST = "POST /board-vision/answers";
const DAY = dayNumber(new Date());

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

function storeSession(userId: string, accessToken: string, email: string) {
  localStorage.setItem(
    mainKey,
    JSON.stringify({
      ...authSession(userId, accessToken, email),
      expires_at: Math.floor(Date.now() / 1000) + 3600,
    }),
  );
}

const bearer = (headers: Headers) => headers.get("authorization");

const progressOfA = savedFrom(
  progressWith({ fw: squares({ mastered: 41, known: 9, learning: 8 }) }),
);
const progressOfB = savedFrom(progressWith({ fw: squares({ mastered: 5 }) }));

function backend(extra: Parameters<typeof fakeServer>[0] = {}) {
  return fakeServer({
    "POST /auth/v1/token": () =>
      new Response(
        JSON.stringify(authSession("user-b", "access-b", "b@example.com")),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
    "GET /board-vision/progress": (call) =>
      reply(
        bearer(call.headers) === "Bearer access-b" ? progressOfB : progressOfA,
      ),
    ...extra,
  });
}

async function openAsA() {
  storeSession("user-a", "access-a", "a@example.com");
  const client = createQueryClient();
  await watchSession(client);
  window.history.pushState(null, "", "/board-vision");
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={createAppRouter(client)} />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 1 });
  return client;
}

async function bSignsInInTheSecondTab() {
  const tab = await secondTab();
  await tab.signInWithPassword({
    email: "b@example.com",
    password: "placeholder",
  });
}

const stepCard = () =>
  screen.getByRole("region", { name: "Find the square, White's side" });

const mastered = (count: number) =>
  waitFor(() =>
    expect(stepCard().textContent).toContain(`${count} of 64 squares mastered`),
  );

const notMastered = (count: number) =>
  expect(stepCard().textContent).not.toContain(
    `${count} of 64 squares mastered`,
  );

beforeEach(() => {
  localStorage.clear();
});

test("the progress of one account is gone from the page, and the next account's is loaded with its own token, when another tab signs in as someone else", async () => {
  const server = backend();
  await openAsA();
  await mastered(41);

  await bSignsInInTheSecondTab();

  await mastered(5);
  notMastered(41);
  const asked = server.calls
    .filter((call) => call.key === "GET /board-vision/progress")
    .map((call) => bearer(call.headers));
  expect(asked).toEqual(["Bearer access-a", "Bearer access-b"]);
});

test("the saved progress and the answers waiting to be sent are cleared with the cache when another account is shown", async () => {
  backend();
  const client = await openAsA();
  await mastered(41);
  recordAnswer(client, { step: "fw", item: "e4", ok: true, ms: 800 }, DAY, 1);
  expect(client.getQueryData(UNSAVED_KEY)).toHaveLength(1);

  await bSignsInInTheSecondTab();

  await waitFor(() => expect(currentUserId()).toBe("user-b"));
  await mastered(5);
  expect(client.getQueryData(UNSAVED_KEY) ?? []).toEqual([]);
  const shown = client.getQueryData<{
    steps: { fw: Record<string, { state: string }> };
  }>(PROGRESS_KEY);
  expect(shown?.steps.fw.e4?.state).toBe("new");
});

test("a save that was out when the account changed is never shown to the new account and never sent again for it", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const store = boardVisionStore();
  const server = backend({
    [POST]: async (call) => {
      await held;
      return reply(store.answer(call.body as never));
    },
  });
  const client = await openAsA();
  await mastered(41);
  recordAnswer(client, { step: "fw", item: "e4", ok: true, ms: 800 }, DAY, 1);
  flushUnsaved(client);
  await waitFor(() => expect(server.count(POST)).toBe(1));

  await bSignsInInTheSecondTab();
  await mastered(5);
  release();
  await new Promise((done) => setTimeout(done, 200));

  notMastered(41);
  await mastered(5);
  const posts = server.calls.filter((call) => call.key === POST);
  expect(posts.map((call) => bearer(call.headers))).toEqual([
    "Bearer access-a",
  ]);
  expect(
    client.getQueryData<{ steps: { fw: Record<string, { state: string }> } }>(
      PROGRESS_KEY,
    )?.steps.fw.e4?.state,
  ).toBe("new");
});

test("a refused save stays the old account's business and does not clear the new account's progress", async () => {
  backend({ [POST]: () => failure(422, "stage_locked") });
  const client = await openAsA();
  await mastered(41);

  await bSignsInInTheSecondTab();
  await mastered(5);
  recordAnswer(client, { step: "fw", item: "e4", ok: true, ms: 800 }, DAY, 1);

  expect(client.getQueryData(UNSAVED_KEY)).toHaveLength(1);
  expect(screen.queryByRole("alert")).toBeNull();
});
