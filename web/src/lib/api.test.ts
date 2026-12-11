import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { z } from "zod";
import { auth } from "@/auth/client";
import { currentUserId, watchSession } from "@/auth/session";
import { failure, fakeServer, page, plain, reply } from "@/test/fakeServer";
import { otherTab } from "@/test/otherTab";
import { secondTab } from "@/test/secondTab";
import {
  ApiError,
  BAD_RESPONSE,
  NETWORK_ERROR,
  request,
  requestPage,
} from "./api";

vi.unmock("@/auth/client");

const mainKey = "supabase.auth.token";
const goals = z.array(z.object({ site: z.string() }));
const token = "POST /auth/v1/token";

function authSession(userId: string, accessToken: string) {
  return {
    access_token: accessToken,
    refresh_token: `refresh-for-${accessToken}`,
    token_type: "bearer",
    expires_in: 3600,
    user: {
      id: userId,
      aud: "authenticated",
      app_metadata: {},
      user_metadata: {},
    },
  };
}

function authReply(body: object, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

async function startSignedIn(userId = "user-1", accessToken = "access-1") {
  localStorage.setItem(
    mainKey,
    JSON.stringify({
      ...authSession(userId, accessToken),
      expires_at: Math.floor(Date.now() / 1000) + 3600,
    }),
  );
  await watchSession(new QueryClient());
}

function bearer(headers: Headers) {
  return headers.get("authorization");
}

async function storedAccessToken() {
  return (await auth.getSession()).data.session?.access_token;
}

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

test("sends the token and the body to the API and returns the checked data", async () => {
  const server = fakeServer({
    "PUT /goals/chesscom/rapid": () => reply([{ site: "chesscom" }]),
  });
  await startSignedIn();

  const result = await request("PUT", "/goals/chesscom/rapid", goals, {
    goal_rating: 1000,
  });

  expect(result).toEqual([{ site: "chesscom" }]);
  const [call] = server.calls;
  expect(call.url.href).toBe("http://localhost:8000/goals/chesscom/rapid");
  expect(bearer(call.headers)).toBe("Bearer access-1");
  expect(call.headers.get("content-type")).toBe("application/json");
  expect(call.body).toEqual({ goal_rating: 1000 });
});

test("reads a page with its numbers", async () => {
  fakeServer({
    "GET /games": () =>
      page([{ site: "chesscom" }], { page: 2, total: 21, reviewing: 1 }),
  });
  await startSignedIn();

  expect(await requestPage("/games?page=2", goals)).toEqual({
    data: [{ site: "chesscom" }],
    meta: { limit: 20, page: 2, total: 21, reviewing: 1 },
  });
});

test("reads a page past the end, which has no rows and a total", async () => {
  fakeServer({ "GET /games": () => page([], { page: 9, total: 21 }) });
  await startSignedIn();

  expect(await requestPage("/games?page=9", goals)).toEqual({
    data: [],
    meta: { limit: 20, page: 9, total: 21, reviewing: 0 },
  });
});

test.each([
  ["no meta", () => reply([])],
  [
    "a total that is not a count",
    () =>
      new Response(
        JSON.stringify({
          success: true,
          data: [],
          meta: { limit: 20, page: 1, total: -1, reviewing: 0 },
        }),
      ),
  ],
])("a page with %s is a bad response", async (_name, answer) => {
  fakeServer({ "GET /games": answer });
  await startSignedIn();

  await expect(requestPage("/games", goals)).rejects.toMatchObject({
    code: BAD_RESPONSE,
  });
});

test.each(["page", "total", "reviewing"])(
  "a meta missing its page keys: %s missing is a bad response",
  async (key) => {
    fakeServer({ "GET /games": () => page([], { [key]: undefined }) });
    await startSignedIn();

    await expect(requestPage("/games", goals)).rejects.toMatchObject({
      code: BAD_RESPONSE,
    });
  },
);

test("sends no content type when there is no body", async () => {
  const server = fakeServer({ "GET /goals": () => reply([]) });
  await startSignedIn();

  await request("GET", "/goals", goals);

  expect(server.calls[0].headers.has("content-type")).toBe(false);
});

test.each([
  [400, "bad_request"],
  [404, "not_found"],
  [405, "method_not_allowed"],
  [409, "different_username_linked"],
  [409, "sync_in_progress"],
  [409, "sync_already_running"],
  [409, "account_not_linked"],
  [413, "payload_too_large"],
  [422, "invalid_request"],
  [429, "rate_limited"],
  [429, "sync_limit_reached"],
  [500, "internal_error"],
  [503, "service_unavailable"],
])(
  "a %i answer %s becomes an ApiError with its code and request ID",
  async (status, code) => {
    fakeServer({ "GET /goals": () => failure(status, code, "req-42") });
    await startSignedIn();

    const error = await request("GET", "/goals", goals).catch(
      (e: unknown) => e,
    );

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ code, requestId: "req-42" });
  },
);

test("an answer that is not our error format has no request ID", async () => {
  fakeServer({ "GET /goals": () => plain(502, "<html>Bad gateway</html>") });
  await startSignedIn();

  const error = await request("GET", "/goals", goals).catch((e: unknown) => e);

  expect(error).toMatchObject({ code: BAD_RESPONSE, requestId: undefined });
});

test("a success that does not match its schema is a bad response", async () => {
  fakeServer({ "GET /goals": () => reply([{ site: 5 }]) });
  await startSignedIn();

  await expect(request("GET", "/goals", goals)).rejects.toMatchObject({
    code: BAD_RESPONSE,
  });
});

test("a success with no data is a bad response", async () => {
  fakeServer({ "GET /goals": () => authReply({ success: true }) });
  await startSignedIn();

  await expect(request("GET", "/goals", goals)).rejects.toMatchObject({
    code: BAD_RESPONSE,
  });
});

test("no answer at all is a network error", async () => {
  vi.stubGlobal("fetch", () =>
    Promise.reject(new TypeError("Failed to fetch")),
  );
  await startSignedIn();

  await expect(request("GET", "/goals", goals)).rejects.toMatchObject({
    code: NETWORK_ERROR,
  });
});

test("sends nothing when nobody is signed in", async () => {
  const server = fakeServer({ "GET /goals": () => reply([]) });
  await watchSession(new QueryClient());

  await expect(request("GET", "/goals", goals)).rejects.toMatchObject({
    code: "unauthorized",
  });
  expect(server.calls).toEqual([]);
});

test("a 401 refreshes the session once and repeats the request with the new token", async () => {
  const server = fakeServer({
    "GET /goals": (call) =>
      bearer(call.headers) === "Bearer access-2"
        ? reply([{ site: "chesscom" }])
        : failure(401, "unauthorized"),
    [token]: () => authReply(authSession("user-1", "access-2")),
  });
  await startSignedIn();

  const result = await request("GET", "/goals", goals);

  expect(result).toEqual([{ site: "chesscom" }]);
  expect(server.keys()).toEqual(["GET /goals", token, "GET /goals"]);
  expect(await storedAccessToken()).toBe("access-2");
  expect(currentUserId()).toBe("user-1");
});

test("two requests that get a 401 together refresh once", async () => {
  const server = fakeServer({
    "GET /goals": (call) =>
      bearer(call.headers) === "Bearer access-2"
        ? reply([])
        : failure(401, "unauthorized"),
    [token]: async () => {
      await new Promise((resolve) => setTimeout(resolve, 20));
      return authReply(authSession("user-1", "access-2"));
    },
  });
  await startSignedIn();
  const refresh = vi.spyOn(auth, "refreshSession");

  const both = await Promise.all([
    request("GET", "/goals", goals),
    request("GET", "/goals", goals),
  ]);

  expect(both).toEqual([[], []]);
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(server.count(token)).toBe(1);
  expect(server.count("GET /goals")).toBe(4);
});

test("a 401 that arrives after another request renewed the session does not refresh again", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let first = true;
  const server = fakeServer({
    "GET /goals": async (call) => {
      if (bearer(call.headers) === "Bearer access-2") return reply([]);
      if (first) {
        first = false;
        return failure(401, "unauthorized");
      }
      await held;
      return failure(401, "unauthorized");
    },
    [token]: () => authReply(authSession("user-1", "access-2")),
  });
  await startSignedIn();
  const refresh = vi.spyOn(auth, "refreshSession");

  const early = request("GET", "/goals", goals);
  const late = request("GET", "/goals", goals);
  await early;
  release();
  await late;

  expect(refresh).toHaveBeenCalledTimes(1);
  expect(server.count(token)).toBe(1);
});

test("a second 401 after the refresh signs this device out", async () => {
  const server = fakeServer({
    "GET /goals": () => failure(401, "unauthorized", "req-9"),
    [token]: () => authReply(authSession("user-1", "access-2")),
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await startSignedIn();

  const error = await request("GET", "/goals", goals).catch((e: unknown) => e);

  expect(error).toMatchObject({ code: "unauthorized", requestId: "req-9" });
  expect(server.count(token)).toBe(1);
  expect(server.count("GET /goals")).toBe(2);
  await vi.waitFor(() => expect(currentUserId()).toBeNull());
  expect((await auth.getSession()).data.session).toBeNull();
});

test("a refresh the server rejects ends the session and repeats nothing", async () => {
  const server = fakeServer({
    "GET /goals": () => failure(401, "unauthorized"),
    [token]: () =>
      authReply(
        { error_code: "refresh_token_not_found", msg: "Invalid Refresh Token" },
        400,
      ),
  });
  await startSignedIn();

  await expect(request("GET", "/goals", goals)).rejects.toMatchObject({
    code: "unauthorized",
  });

  expect(server.count("GET /goals")).toBe(1);
  await vi.waitFor(() => expect(currentUserId()).toBeNull());
});

test("a refresh that cannot reach the server keeps the session", async () => {
  vi.useFakeTimers({ toFake: ["setTimeout", "Date"] });
  try {
    fakeServer({
      "GET /goals": () => failure(401, "unauthorized"),
      [token]: () => {
        throw new TypeError("Failed to fetch");
      },
    });
    await startSignedIn();
    const pending = request("GET", "/goals", goals).catch((e: unknown) => e);

    await vi.advanceTimersByTimeAsync(40_000);

    expect(await pending).toMatchObject({ code: NETWORK_ERROR });
    expect(currentUserId()).toBe("user-1");
    expect(await storedAccessToken()).toBe("access-1");
  } finally {
    vi.useRealTimers();
  }
});

function settle() {
  return new Promise((resolve) => setTimeout(resolve, 30));
}

function refreshes(server: ReturnType<typeof fakeServer>) {
  return server.calls.filter(
    (call) => call.url.searchParams.get("grant_type") === "refresh_token",
  ).length;
}

async function signInAs(userId: string, accessToken: string) {
  await auth.signInWithPassword({
    email: "other@example.com",
    password: "placeholder",
  });
  expect(currentUserId()).toBe(userId);
  expect(await storedAccessToken()).toBe(accessToken);
}

test("a 401 meant for the old user neither refreshes nor signs out the new one", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const server = fakeServer({
    "GET /goals": async () => {
      await held;
      return failure(401, "unauthorized");
    },
    "POST /auth/v1/token": () => authReply(authSession("user-2", "access-b")),
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await startSignedIn("user-1", "access-a");
  const old = request("GET", "/goals", goals).catch((e: unknown) => e);

  await signInAs("user-2", "access-b");
  release();

  expect(await old).toMatchObject({ code: "unauthorized" });
  await settle();
  expect(server.count("GET /goals")).toBe(1);
  expect(refreshes(server)).toBe(0);
  expect(server.count("POST /auth/v1/logout")).toBe(0);
  expect(currentUserId()).toBe("user-2");
  expect(await storedAccessToken()).toBe("access-b");
});

test("a repeated 401 meant for the old user does not sign out the new one", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let sent = 0;
  const server = fakeServer({
    "GET /goals": async () => {
      sent += 1;
      if (sent === 2) await held;
      return failure(401, "unauthorized");
    },
    "POST /auth/v1/token": async (call) => {
      if (call.url.searchParams.get("grant_type") === "refresh_token") {
        return authReply(authSession("user-1", "access-a2"));
      }
      return authReply(authSession("user-2", "access-b"));
    },
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await startSignedIn("user-1", "access-a");
  const old = request("GET", "/goals", goals).catch((e: unknown) => e);
  await vi.waitFor(() => expect(sent).toBe(2));

  await signInAs("user-2", "access-b");
  release();

  expect(await old).toMatchObject({ code: "unauthorized" });
  await settle();
  expect(refreshes(server)).toBe(1);
  expect(server.count("POST /auth/v1/logout")).toBe(0);
  expect(currentUserId()).toBe("user-2");
  expect(await storedAccessToken()).toBe("access-b");
});

test("gives up on a request nobody answers after 30 seconds", async () => {
  const timeout = new AbortController();
  const timeoutFor = vi
    .spyOn(AbortSignal, "timeout")
    .mockReturnValue(timeout.signal);
  vi.stubGlobal(
    "fetch",
    (_url: unknown, init: RequestInit) =>
      new Promise((_resolve, reject) =>
        init.signal?.addEventListener("abort", () =>
          reject(new DOMException("timed out", "TimeoutError")),
        ),
      ),
  );
  await startSignedIn();
  const pending = request("GET", "/goals", goals).catch((e: unknown) => e);

  await vi.waitFor(() => expect(timeoutFor).toHaveBeenCalledWith(30_000));
  timeout.abort();

  expect(await pending).toMatchObject({ code: NETWORK_ERROR });
});

function holdTheNextReadOfTheSession() {
  const read = Storage.prototype.getItem;
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  let started = () => {};
  const begun = new Promise<void>((resolve) => (started = resolve));
  let held = false;
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(function (
    this: Storage,
    key: string,
  ) {
    const value = read.call(this, key);
    if (key !== mainKey || held) return value;
    held = true;
    started();
    return gate.then(() => value) as never;
  });
  return { begun, release };
}

test("a read that began before another tab signed out does not sign this tab back in", async () => {
  const server = fakeServer({
    "GET /goals": () => reply([]),
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await startSignedIn("user-1", "access-a");
  const read = holdTheNextReadOfTheSession();
  const pending = request("GET", "/goals", goals).catch((e: unknown) => e);
  await read.begun;
  const tab = otherTab();
  await tab.client.signOut({ scope: "local" });
  await vi.waitFor(() => expect(currentUserId()).toBeUndefined());

  read.release();

  expect(await pending).toMatchObject({ code: "unauthorized" });
  tab.storageCatchesUp();
  expect(currentUserId()).toBeNull();
  expect(server.count("GET /goals")).toBe(0);
});

test("sends nothing while another tab's change waits for storage", async () => {
  const server = fakeServer({
    "GET /goals": () => reply([]),
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await startSignedIn("user-1", "access-a");
  const tab = otherTab();
  await tab.client.signOut({ scope: "local" });
  await vi.waitFor(() => expect(currentUserId()).toBeUndefined());

  await expect(request("GET", "/goals", goals)).rejects.toMatchObject({
    code: "unauthorized",
  });
  expect(server.count("GET /goals")).toBe(0);
  tab.storageCatchesUp();
});

test("a 401 that arrives while another tab's change waits for storage neither refreshes nor sends again", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const server = fakeServer({
    "GET /goals": async () => {
      await held;
      return failure(401, "unauthorized");
    },
    "POST /auth/v1/token": () => authReply(authSession("user-1", "access-a2")),
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await startSignedIn("user-1", "access-a");
  const old = request("GET", "/goals", goals).catch((e: unknown) => e);
  await vi.waitFor(() => expect(server.count("GET /goals")).toBe(1));
  const tab = otherTab();
  await tab.client.signOut({ scope: "local" });
  await vi.waitFor(() => expect(currentUserId()).toBeUndefined());

  release();

  expect(await old).toMatchObject({ code: "unauthorized" });
  await settle();
  expect(server.count("GET /goals")).toBe(1);
  expect(refreshes(server)).toBe(0);
  tab.storageCatchesUp();
});

test("a stored session that cannot be renewed while the network is down says the server cannot be reached and does not sign this tab out", async () => {
  vi.useFakeTimers({ toFake: ["setTimeout", "Date"] });
  try {
    const server = fakeServer({
      "GET /goals": () => reply([]),
      [token]: () => {
        throw new TypeError("Failed to fetch");
      },
    });
    await startSignedIn();
    const stored = JSON.parse(localStorage.getItem(mainKey) as string);
    localStorage.setItem(
      mainKey,
      JSON.stringify({
        ...stored,
        expires_at: Math.floor(Date.now() / 1000) - 60,
      }),
    );
    const pending = request("GET", "/goals", goals).catch((e: unknown) => e);

    await vi.advanceTimersByTimeAsync(40_000);

    expect(await pending).toMatchObject({ code: NETWORK_ERROR });
    expect(server.count("GET /goals")).toBe(0);
    expect(currentUserId()).toBe("user-1");
  } finally {
    vi.useRealTimers();
  }
});

function grantOf(call: { url: URL }) {
  return call.url.searchParams.get("grant_type");
}

let overtaken = 0;

async function aRefreshThatAnotherTabOvertakes(
  other: (tab: Awaited<ReturnType<typeof secondTab>>) => Promise<unknown>,
) {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let refreshesSeen = 0;
  const server = fakeServer({
    "GET /goals": (call) =>
      bearer(call.headers) === "Bearer access-2"
        ? reply([{ site: "chesscom" }])
        : failure(401, "unauthorized"),
    [token]: async (call) => {
      if (grantOf(call) !== "refresh_token") {
        return authReply(authSession("user-2", "access-b"));
      }
      refreshesSeen += 1;
      if (refreshesSeen > 1)
        return authReply(authSession("user-1", "access-2"));
      await held;
      return authReply(authSession("user-1", "access-3"));
    },
    "POST /auth/v1/logout": () => new Response(null, { status: 204 }),
  });
  await startSignedIn("user-1", `access-old-${(overtaken += 1)}`);
  const pending = request("GET", "/goals", goals).catch((e: unknown) => e);
  await vi.waitFor(() => expect(refreshesSeen).toBe(1));
  await other(await secondTab());
  release();
  return { server, outcome: await pending };
}

test("a refresh that auth-js discards because another tab already rotated the token uses the session that tab stored", async () => {
  const { server, outcome } = await aRefreshThatAnotherTabOvertakes((tab) =>
    tab.refreshSession(),
  );

  expect(outcome).toEqual([{ site: "chesscom" }]);
  expect(server.count("POST /auth/v1/logout")).toBe(0);
  expect(currentUserId()).toBe("user-1");
  expect(await storedAccessToken()).toBe("access-2");
  expect(server.count("GET /goals")).toBe(2);
});

test("a refresh that auth-js discards because someone else signed in sends nothing for them and signs nobody out", async () => {
  const { server, outcome } = await aRefreshThatAnotherTabOvertakes((tab) =>
    tab.signInWithPassword({ email: "b@example.com", password: "placeholder" }),
  );

  expect(outcome).toMatchObject({ code: "unauthorized" });
  await settle();
  expect(server.count("GET /goals")).toBe(1);
  expect(server.count("POST /auth/v1/logout")).toBe(0);
  expect(currentUserId()).toBe("user-2");
  expect(await storedAccessToken()).toBe("access-b");
});

test("a refresh that auth-js discards because the stored session is gone signs this tab out", async () => {
  const { server, outcome } = await aRefreshThatAnotherTabOvertakes((tab) =>
    tab.signOut({ scope: "local" }),
  );

  expect(outcome).toMatchObject({ code: "unauthorized" });
  expect(server.count("GET /goals")).toBe(1);
  expect(currentUserId()).toBeNull();
  expect((await auth.getSession()).data.session).toBeNull();
});

test("a request made for the user who started an action sends nothing once someone else is shown", async () => {
  const server = fakeServer({
    "GET /goals": () => reply([]),
    [token]: () => authReply(authSession("user-2", "access-b")),
  });
  await startSignedIn("user-1", "access-a");
  await signInAs("user-2", "access-b");

  await expect(
    request("GET", "/goals", goals, undefined, "user-1"),
  ).rejects.toMatchObject({ code: "unauthorized" });

  expect(server.count("GET /goals")).toBe(0);
  await request("GET", "/goals", goals, undefined, "user-2");
  expect(bearer(server.calls.at(-1)!.headers)).toBe("Bearer access-b");
});

test("a request that was renewed after another user took over is not repeated for the old one", async () => {
  const { server } = await aRefreshThatAnotherTabOvertakes((tab) =>
    tab.signInWithPassword({ email: "b@example.com", password: "placeholder" }),
  );

  expect(server.count("GET /goals")).toBe(1);
});
