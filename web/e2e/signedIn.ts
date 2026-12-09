import type { Page } from "@playwright/test";
import { API_ORIGIN, AUTH_ORIGIN, aSession } from "./fakeApi";
import { SESSION_KEY } from "./storage";

export const users = {
  a: {
    id: "user-a",
    email: "a@example.com",
    token: "access-a",
    goal: [850, 1000],
  },
  b: {
    id: "user-b",
    email: "b@example.com",
    token: "access-b",
    goal: [1500, 2000],
  },
  c: {
    id: "user-c",
    email: "c@example.com",
    token: "access-c",
    goal: [2100, 2200],
  },
} as const;

export type UserName = keyof typeof users;

export function goalText(user: UserName) {
  const [current, goal] = users[user].goal;
  return `chess.com Rapid: ${current} to ${goal}`;
}

export function goalsFor(token: string | undefined) {
  const user = Object.values(users).find((u) => token?.startsWith(u.token));
  if (!user) return [];
  return [
    {
      site: "chesscom",
      time_class: "rapid",
      current_rating: user.goal[0],
      goal_rating: user.goal[1],
    },
  ];
}

export function sessionOf(user: UserName, token: string = users[user].token) {
  return aSession(users[user].id, users[user].email, token);
}

type AuthCall = { path: string; grant: string | null };
type AuthAnswer = { status: number; body: unknown };

export async function answerAuth(
  page: Page,
  answer: (call: AuthCall) => AuthAnswer | Promise<AuthAnswer>,
) {
  const calls: AuthCall[] = [];
  await page.route(`${AUTH_ORIGIN}/**`, async (route) => {
    const request = route.request();
    const cors = {
      "access-control-allow-origin": request.headers()["origin"] ?? "",
      "access-control-allow-headers":
        request.headers()["access-control-request-headers"] ?? "",
      "access-control-allow-methods": "GET, POST, PUT, DELETE",
    };
    if (request.method() === "OPTIONS") {
      await route.fulfill({ status: 204, headers: cors });
      return;
    }
    const url = new URL(request.url());
    const call = {
      path: url.pathname,
      grant: url.searchParams.get("grant_type"),
    };
    calls.push(call);
    const { status, body } = await answer(call);
    try {
      await route.fulfill({
        status,
        headers: { ...cors, "content-type": "application/json" },
        body: body === null ? "" : JSON.stringify(body),
      });
    } catch {
      // the page was closed while this answer was held
    }
  });
  return calls;
}

export function signInAs(user: UserName) {
  return (call: AuthCall): AuthAnswer => {
    if (call.path === "/auth/v1/token") {
      return { status: 200, body: sessionOf(user) };
    }
    return { status: call.path === "/auth/v1/logout" ? 204 : 404, body: null };
  };
}

export async function seed(page: Page, user: UserName) {
  await page.addInitScript(
    ([key, session]) => {
      if (!sessionStorage.getItem("seeded")) {
        localStorage.setItem(key, session);
        sessionStorage.setItem("seeded", "1");
      }
    },
    [SESSION_KEY, JSON.stringify(sessionOf(user))],
  );
}

export function storedUser(page: Page) {
  return page.evaluate((key) => {
    try {
      const stored = JSON.parse(localStorage.getItem(key) ?? "null") as {
        user?: { id?: string };
      } | null;
      return stored?.user?.id ?? null;
    } catch {
      return null;
    }
  }, SESSION_KEY);
}

export function deferred() {
  let resolve!: () => void;
  const promise = new Promise<void>((done) => (resolve = done));
  return { promise, resolve };
}

export async function holdRequest(
  page: Page,
  calls: { key: string; body: unknown; token: string | undefined }[],
  method: string,
  path: string,
  data: unknown,
  refusal?: { status: number; code: string },
) {
  const answerNow = deferred();
  await page.route(`${API_ORIGIN}${path}`, async (route) => {
    const request = route.request();
    if (request.method() !== method) return route.fallback();
    calls.push({
      key: `${method} ${path}`,
      body: request.postDataJSON(),
      token: request.headers()["authorization"]?.replace("Bearer ", ""),
    });
    await answerNow.promise;
    await route.fulfill({
      status: refusal?.status ?? 200,
      headers: {
        "access-control-allow-origin": request.headers()["origin"] ?? "",
        "content-type": "application/json",
      },
      body: JSON.stringify(
        refusal
          ? {
              success: false,
              data: null,
              error: {
                code: refusal.code,
                message: refusal.code,
                request_id: "req-held",
              },
            }
          : { success: true, data, error: null },
      ),
    });
  });
  return answerNow.resolve;
}
