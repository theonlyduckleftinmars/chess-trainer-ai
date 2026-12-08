import { afterEach, expect, test, vi } from "vitest";

vi.unmock("@/auth/client");

afterEach(() => {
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

test("refuses to start without a valid Supabase address", async () => {
  vi.stubEnv("VITE_SUPABASE_URL", "javascript:alert(1)");

  await expect(import("@/env")).rejects.toThrow();
});

test("refuses to start without a publishable key", async () => {
  vi.stubEnv("VITE_SUPABASE_PUBLISHABLE_KEY", "");

  await expect(import("@/env")).rejects.toThrow();
});
