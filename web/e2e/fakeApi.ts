import type { Page } from "@playwright/test";

export const API_ORIGIN = "http://localhost:54398";

type Answer = { status?: number; data: unknown };
type Answerer = Answer | ((body: unknown, token: string | undefined) => Answer);

export async function answerApi(page: Page, answers: Record<string, Answerer>) {
  const calls: { key: string; body: unknown; token: string | undefined }[] = [];
  await page.route(`${API_ORIGIN}/**`, async (route) => {
    const request = route.request();
    const cors = {
      "access-control-allow-origin": request.headers()["origin"] ?? "",
      "access-control-allow-headers": "authorization, content-type",
      "access-control-allow-methods": "GET, POST, PUT, DELETE",
    };
    if (request.method() === "OPTIONS") {
      await route.fulfill({ status: 204, headers: cors });
      return;
    }
    const key = `${request.method()} ${new URL(request.url()).pathname}`;
    const body: unknown = request.postDataJSON();
    const token = request.headers()["authorization"]?.replace("Bearer ", "");
    calls.push({ key, body, token });
    const answer = answers[key];
    const { status = 200, data } =
      typeof answer === "function"
        ? answer(body, token)
        : (answer ?? { status: 500, data: null });
    await route.fulfill({
      status,
      headers: { ...cors, "content-type": "application/json" },
      body: JSON.stringify({ success: true, data, error: null }),
    });
  });
  return calls;
}

export const AUTH_ORIGIN = "http://localhost:54399";

export function aSession(id: string, email: string, accessToken: string) {
  return {
    access_token: accessToken,
    refresh_token: `refresh-${accessToken}`,
    token_type: "bearer",
    expires_in: 3600,
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    user: {
      id,
      aud: "authenticated",
      app_metadata: {},
      user_metadata: {},
      created_at: "2026-12-08T00:00:00Z",
      email,
    },
  };
}

export async function answerSignIn(page: Page, session: object) {
  await page.route(`${AUTH_ORIGIN}/**`, async (route) => {
    const request = route.request();
    const cors = {
      "access-control-allow-origin": request.headers()["origin"] ?? "",
      "access-control-allow-headers":
        request.headers()["access-control-request-headers"] ?? "",
      "access-control-allow-methods": "POST",
    };
    if (request.method() === "OPTIONS") {
      await route.fulfill({ status: 204, headers: cors });
      return;
    }
    await route.fulfill({
      status: new URL(request.url()).pathname === "/auth/v1/token" ? 200 : 404,
      headers: { ...cors, "content-type": "application/json" },
      body: JSON.stringify(session),
    });
  });
}
