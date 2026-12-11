import { afterEach, expect, test, vi } from "vitest";

vi.unmock("@/auth/client");

afterEach(() => {
  Reflect.deleteProperty(navigator, "locks");
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.resetModules();
  window.history.pushState(null, "", "/");
  localStorage.clear();
});

function stubFetch(status: number, body: object) {
  const fetchMock = vi.fn(
    async () =>
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

test("sends the publishable key to the Supabase auth URL", async () => {
  const fetchMock = stubFetch(400, {
    code: 400,
    error_code: "invalid_credentials",
    msg: "Invalid login credentials",
  });
  const { auth } = await import("./client");

  const { error } = await auth.signInWithPassword({
    email: "a@example.com",
    password: "wrong password",
  });

  const [url, init] = fetchMock.mock.calls[0] as unknown as [
    string,
    RequestInit,
  ];
  expect(url).toBe("http://localhost:54321/auth/v1/token?grant_type=password");
  expect(new Headers(init.headers).get("apikey")).toBe("test-publishable-key");
  expect(error?.code).toBe("invalid_credentials");
});

test("does not exchange a code found in the address", async () => {
  stubFetch(200, {});
  const first = (await import("./client")).auth;
  await first.resetPasswordForEmail("a@example.com");
  vi.resetModules();
  window.history.pushState(null, "", "/?code=abc");
  const fetchMock = stubFetch(400, {});
  const { auth } = await import("./client");

  await auth.getSession();

  expect(fetchMock).not.toHaveBeenCalled();
});

test("does not exchange the code and state Lichess sends to the verify page", async () => {
  stubFetch(200, {});
  const first = (await import("./client")).auth;
  await first.resetPasswordForEmail("a@example.com");
  vi.resetModules();
  const state = "s".repeat(43);
  window.history.pushState(
    null,
    "",
    `/settings/lichess?code=liu_abc&state=${state}`,
  );
  const fetchMock = stubFetch(400, {});
  const { auth, confirmationAuth } = await import("./client");

  await auth.getSession();
  await confirmationAuth.getSession();

  expect(fetchMock).not.toHaveBeenCalled();
  expect(window.location.search).toBe(`?code=liu_abc&state=${state}`);
});

test("both clients are pinned to never read a session from the address", async () => {
  const { auth, confirmationAuth } = await import("./client");

  for (const client of [auth, confirmationAuth]) {
    expect(
      (client as unknown as { detectSessionInUrl: boolean }).detectSessionInUrl,
    ).toBe(false);
  }
});

test("a local sign-out removes the stored session even when the server is unreachable", async () => {
  localStorage.setItem(
    "supabase.auth.token",
    JSON.stringify({
      access_token: "access",
      refresh_token: "refresh",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      user: { id: "user-1", aud: "authenticated" },
    }),
  );
  const fetchMock = vi.fn(async () => {
    throw new TypeError("Failed to fetch");
  });
  vi.stubGlobal("fetch", fetchMock);
  const { auth } = await import("./client");
  expect((await auth.getSession()).data.session).not.toBeNull();

  const { error } = await auth.signOut({ scope: "local" });

  expect(fetchMock).toHaveBeenCalledTimes(1);
  expect(error).not.toBeNull();
  expect((await auth.getSession()).data.session).toBeNull();
});

test("refuses to start without a valid Supabase address", async () => {
  vi.stubEnv("VITE_SUPABASE_URL", "javascript:alert(1)");

  await expect(import("@/env")).rejects.toThrow();
});

test("refuses to start without a publishable key", async () => {
  vi.stubEnv("VITE_SUPABASE_PUBLISHABLE_KEY", "");

  await expect(import("@/env")).rejects.toThrow();
});

const mainKey = "supabase.auth.token";

function storedSession(userId: string, accessToken: string) {
  return JSON.stringify({
    access_token: accessToken,
    refresh_token: "refresh",
    token_type: "bearer",
    expires_in: 3600,
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    user: { id: userId, aud: "authenticated" },
  });
}

function stubBroadcastChannel() {
  const opened: string[] = [];
  const posted: unknown[] = [];
  vi.stubGlobal(
    "BroadcastChannel",
    class {
      constructor(name: string) {
        opened.push(name);
      }
      addEventListener() {}
      postMessage(message: unknown) {
        posted.push(message);
      }
      close() {}
    },
  );
  return { opened, posted };
}

function stubLocks() {
  const request = vi.fn();
  Object.defineProperty(navigator, "locks", {
    value: { request },
    configurable: true,
  });
  return request;
}

test("confirming a sign-up on the second client leaves the signed-in user and every shared channel alone", async () => {
  const mainSession = storedSession("user-1", "main-access");
  localStorage.setItem(mainKey, mainSession);
  const channels = stubBroadcastChannel();
  const locks = stubLocks();
  const fetchMock = vi.fn(async (url: string) =>
    url.includes("/verify")
      ? new Response(
          JSON.stringify({
            access_token: "confirmed-access",
            refresh_token: "confirmed-refresh",
            token_type: "bearer",
            expires_in: 3600,
            user: { id: "user-2", aud: "authenticated" },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        )
      : new Response(null, { status: 204 }),
  );
  vi.stubGlobal("fetch", fetchMock);
  const { auth, confirmationAuth } = await import("./client");
  const events: string[] = [];
  auth.onAuthStateChange((event) => void events.push(event));
  await auth.getSession();
  await new Promise((resolve) => setTimeout(resolve));
  events.length = 0;
  const channelsBefore = channels.posted.length;

  const verified = await confirmationAuth.verifyOtp({
    type: "signup",
    token_hash: "placeholder",
  });
  expect(verified.data.session?.user.id).toBe("user-2");
  const signedOut = await confirmationAuth.signOut({ scope: "local" });

  expect(signedOut.error).toBeNull();
  expect((await confirmationAuth.getSession()).data.session).toBeNull();
  expect((await auth.getSession()).data.session?.user.id).toBe("user-1");
  expect(localStorage.getItem(mainKey)).toBe(mainSession);
  expect(Object.keys(localStorage)).toEqual([mainKey]);
  expect(sessionStorage.length).toBe(0);
  expect(events).toEqual([]);
  const keyOf = (client: object) =>
    (client as { storageKey: string }).storageKey;
  expect(keyOf(auth)).toBe(mainKey);
  expect(keyOf(confirmationAuth)).not.toBe(mainKey);
  expect(channels.opened).toEqual([mainKey]);
  expect(channels.posted).toHaveLength(channelsBefore);
  expect(locks).not.toHaveBeenCalled();
  const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
  expect(calls.map(([url]) => url)).toEqual([
    "http://localhost:54321/auth/v1/verify",
    "http://localhost:54321/auth/v1/logout?scope=local",
  ]);
  expect(JSON.parse(calls[0][1].body as string)).toMatchObject({
    type: "signup",
    token_hash: "placeholder",
  });
  const logoutHeaders = new Headers(calls[1][1].headers);
  expect(logoutHeaders.get("authorization")).toBe("Bearer confirmed-access");
  expect(logoutHeaders.get("apikey")).toBe("test-publishable-key");
});

test("a sign-out of the second client with no network still removes its session", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.includes("/verify")) {
        return new Response(
          JSON.stringify({
            access_token: "confirmed-access",
            refresh_token: "confirmed-refresh",
            token_type: "bearer",
            expires_in: 3600,
            user: { id: "user-2", aud: "authenticated" },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      throw new TypeError("Failed to fetch");
    }),
  );
  const { confirmationAuth } = await import("./client");
  await confirmationAuth.verifyOtp({
    type: "signup",
    token_hash: "placeholder",
  });

  await confirmationAuth.signOut({ scope: "local" });

  expect((await confirmationAuth.getSession()).data.session).toBeNull();
  expect(localStorage.length).toBe(0);
});

test.each([
  [
    "a refused one-time link",
    403,
    { error_code: "otp_expired" },
    "otp_expired",
  ],
  [
    "a password the server finds weak",
    422,
    { error_code: "weak_password", weak_password: { reasons: ["length"] } },
    "weak_password",
  ],
  [
    "the current password",
    422,
    { error_code: "same_password" },
    "same_password",
  ],
  [
    "a session the server no longer has",
    403,
    { error_code: "session_not_found" },
    "session_not_found",
  ],
  [
    "a session that needs a current password",
    400,
    { error_code: "current_password_required" },
    "current_password_required",
  ],
  [
    "a request limit",
    429,
    { error_code: "over_request_rate_limit" },
    "over_request_rate_limit",
  ],
  [
    "a request limit with no code",
    429,
    { msg: "Too many" },
    "over_request_rate_limit",
  ],
  [
    "the email limit",
    429,
    { error_code: "over_email_send_rate_limit" },
    "over_email_send_rate_limit",
  ],
  ["a bad request with no code", 400, { msg: "Nope" }, ""],
  ["a server error", 500, { msg: "Internal error" }, "unreachable"],
  ["a gateway error", 502, { msg: "Bad gateway" }, "unreachable"],
])(
  "the real client reports %s as %s",
  async (_name, status, body, expected) => {
    stubFetch(status, { code: status, msg: "text we never show", ...body });
    const { auth } = await import("./client");
    const { errorCodeOf } = await import("./errorCode");

    expect(
      await errorCodeOf(auth.verifyOtp({ type: "recovery", token_hash: "x" })),
    ).toBe(expected);
  },
);

test("the real client reports a lost connection as unreachable", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }),
  );
  const { auth } = await import("./client");
  const { errorCodeOf } = await import("./errorCode");

  expect(
    await errorCodeOf(auth.verifyOtp({ type: "recovery", token_hash: "x" })),
  ).toBe("unreachable");
});

test("changing the password with no session sends nothing and reports a missing session", async () => {
  const fetchMock = stubFetch(200, {});
  const { auth } = await import("./client");
  const { errorCodeOf } = await import("./errorCode");

  expect(await errorCodeOf(auth.updateUser({ password: "placeholder" }))).toBe(
    "session_not_found",
  );
  expect(fetchMock).not.toHaveBeenCalled();
});
