import type { Page } from "@playwright/test";
import reviewed from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { answerApi } from "./fakeApi";

const id = (n: number) =>
  `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

export const goal = {
  site: "chesscom",
  time_class: "rapid",
  current_rating: 850,
  goal_rating: 1000,
};

const base = {
  site: "chesscom",
  time_class: "rapid",
  your_color: "white",
  your_source: "rating",
  your_rating: 850,
  goal_rating: 1000,
  same_group: false,
  status: "done",
  error_code: null,
  result: "white",
  ending: "checkmate",
  created_at: "2026-12-10T12:00:00Z",
  updated_at: "2026-12-10T12:00:20Z",
};

const unfinished = { result: null, ending: null };

export const won = { ...base, id: id(1) };
export const lost = { ...base, id: id(2), result: "black" };
export const repetition = {
  ...base,
  id: id(3),
  result: "draw",
  ending: "repetition",
};
export const fiftyMoves = {
  ...base,
  id: id(4),
  result: "draw",
  ending: "fifty_moves",
};
export const timedOut = {
  ...base,
  ...unfinished,
  id: id(5),
  status: "failed",
  error_code: "bot_game_timed_out",
};
export const queued = { ...base, ...unfinished, id: id(6), status: "queued" };
export const running = { ...base, ...unfinished, id: id(7), status: "running" };

export const typical = [won, lost, repetition, timedOut];

export const widest = [
  won,
  lost,
  repetition,
  fiftyMoves,
  { ...fiftyMoves, id: id(8), result: "draw", ending: "move_cap" },
  timedOut,
  { ...timedOut, id: id(9), error_code: "queue_unavailable" },
  {
    ...base,
    id: id(10),
    your_color: "black",
    your_rating: 3333,
    goal_rating: 3500,
    site: "lichess",
    time_class: "correspondence",
    result: "black",
  },
].map((game, index) => ({
  ...game,
  created_at: `2026-11-${10 + index}T12:00:00Z`,
}));

export const playedMoves = reviewed.moves;

export const detail = { ...won, moves: playedMoves };
export const detailWidest = {
  ...fiftyMoves,
  your_color: "black",
  same_group: true,
  moves: playedMoves,
};
export const detailQueued = { ...queued, moves: null };
export const detailRunning = { ...running, moves: null };
export const detailFailed = { ...timedOut, moves: null };

export const missing = { status: 404, data: null, error: "not_found" } as const;

type Options = {
  list?: unknown;
  goals?: unknown;
  detail?: unknown;
  delayMs?: number;
  extra?: Parameters<typeof answerApi>[1];
};

export function answerBotGames(
  page: Page,
  { list = typical, goals = [goal], detail: one, delayMs, extra }: Options = {},
) {
  const shown = (one ?? detail) as { id: string };
  return answerApi(
    page,
    {
      "GET /bot-games": { data: list },
      "GET /goals": { data: goals },
      [`GET /bot-games/${shown.id}`]: { data: shown },
      ...extra,
    },
    { delayMs },
  );
}
