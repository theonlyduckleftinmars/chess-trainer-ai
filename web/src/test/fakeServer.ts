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

export function page(
  games: unknown[],
  meta: Partial<{
    limit: number;
    page: number;
    total: number;
    reviewing: number;
  }> = {},
) {
  const reviewing = games.filter((game) =>
    ["queued", "running"].includes(
      (game as { analysis_status?: string }).analysis_status ?? "",
    ),
  ).length;
  return json(200, {
    success: true,
    data: games,
    error: null,
    meta: { limit: 20, page: 1, total: games.length, reviewing, ...meta },
  });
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
    init?.signal?.throwIfAborted();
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
    const signal = init?.signal;
    if (!signal) return handler(call);
    return Promise.race([
      handler(call),
      new Promise<never>((_, reject) =>
        signal.addEventListener("abort", () => reject(signal.reason), {
          once: true,
        }),
      ),
    ]);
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

export const verifiedAt = "2026-12-11T10:00:00Z";

export const lichessAccount = {
  site: "lichess",
  username: "rook_roller",
  last_synced_at: null,
  verified_at: verifiedAt,
};

export const unverifiedLichessAccount = {
  ...lichessAccount,
  verified_at: null,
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

let gameNumber = 0;

export type FakeGame = Record<string, unknown> & {
  id: string;
  played_at: string;
  analysis_status: string;
  analysis_error: string | null;
  counts: { inaccuracy: number; mistake: number; blunder: number } | null;
};

export function aGame(overrides: Record<string, unknown> = {}): FakeGame {
  gameNumber += 1;
  return {
    id: `00000000-0000-4000-8000-${String(gameNumber).padStart(12, "0")}`,
    site: "chesscom",
    external_id: `live-${gameNumber}`,
    played_at: "2026-12-07T12:00:00Z",
    time_class: "rapid",
    user_color: "white",
    result: "win",
    user_rating: 850,
    opponent_rating: 872,
    analysis_status: "none",
    analysis_error: null,
    counts: null,
    opening: null,
    ...overrides,
  };
}
