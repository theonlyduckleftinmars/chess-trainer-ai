import { vi } from "vitest";

export type Call = {
  key: string;
  url: URL;
  headers: Headers;
  body: unknown;
};

type Handler = (call: Call) => Response | Promise<Response>;

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export function reply(data: unknown, status = 200) {
  return json(status, { success: true, data, error: null });
}

export function failure(status: number, code: string, requestId = "req-1") {
  return json(status, {
    success: false,
    data: null,
    error: { code, message: `The server says ${code}`, request_id: requestId },
  });
}

export function plain(status: number, body: string) {
  return new Response(body, { status });
}

export function fakeServer(handlers: Record<string, Handler>) {
  const calls: Call[] = [];
  const mock = vi.fn(async (input: URL | string, init?: RequestInit) => {
    const url = new URL(String(input));
    const call: Call = {
      key: `${init?.method ?? "GET"} ${url.pathname}`,
      url,
      headers: new Headers(init?.headers),
      body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
    };
    calls.push(call);
    const handler = handlers[call.key];
    if (!handler) return json(500, { msg: `unexpected ${call.key}` });
    return handler(call);
  });
  vi.stubGlobal("fetch", mock);
  return {
    calls,
    keys: () => calls.map((call) => call.key),
    count: (key: string) => calls.filter((call) => call.key === key).length,
  };
}

export const chesscomAccount = {
  site: "chesscom",
  username: "rook_roller",
  last_synced_at: null,
};

export function aSync(overrides: Record<string, unknown> = {}) {
  return {
    id: "00000000-0000-4000-8000-000000000001",
    site: "chesscom",
    status: "queued",
    imported_count: 0,
    skipped_count: 0,
    error_code: null,
    ...overrides,
  };
}

export function aGoal(overrides: Record<string, unknown> = {}) {
  return {
    site: "chesscom",
    time_class: "rapid",
    current_rating: 850,
    goal_rating: 1000,
    ...overrides,
  };
}
