import type { Page } from "@playwright/test";

export const API_ORIGIN = "http://localhost:54398";

type Answer = { status?: number; data: unknown };
type Answerer = Answer | ((body: unknown) => Answer);

export async function answerApi(page: Page, answers: Record<string, Answerer>) {
  const calls: { key: string; body: unknown }[] = [];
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
    calls.push({ key, body });
    const answer = answers[key];
    const { status = 200, data } =
      typeof answer === "function"
        ? answer(body)
        : (answer ?? { status: 500, data: null });
    await route.fulfill({
      status,
      headers: { ...cors, "content-type": "application/json" },
      body: JSON.stringify({ success: true, data, error: null }),
    });
  });
  return calls;
}
