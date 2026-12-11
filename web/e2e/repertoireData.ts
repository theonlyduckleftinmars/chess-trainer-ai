import type { Page } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";

const row = {
  opening: "Sicilian Defense",
  games: 10,
  wins: 6,
  draws: 1,
  losses: 3,
  left_book_first: 0.4,
  average_exit_ply: 11.6,
};

export const repertoire = {
  untagged_games: 2,
  left_out: { white: 12, black: 0 },
  white: [
    row,
    {
      ...row,
      opening: "Scandinavian Defense",
      games: 100,
      wins: 100,
      draws: 0,
      losses: 0,
      left_book_first: 1,
      average_exit_ply: 20.3,
    },
  ],
  black: [],
};

const widestFigures = {
  draws: 0,
  losses: 0,
  left_book_first: 1,
  average_exit_ply: 30,
};

export const bothSides = { ...repertoire, black: repertoire.white.slice(0, 1) };

export const widestNames = {
  ...repertoire,
  white: [
    ["Blumenfeld Countergambit Accepted", 500],
    ["Hippopotamus Defense", 499],
    ["Scandinavian Defense", 120],
    ["Blackmar-Diemer Gambit Declined", 321],
    ["Queen's Indian Defense, with e3, Bb4+ Line", 111],
  ].map(([opening, games]) => ({
    ...row,
    ...widestFigures,
    opening,
    games,
    wins: games,
  })),
};

const game = {
  id: "00000000-0000-4000-8000-000000000001",
  site: "chesscom",
  external_id: "live-1",
  played_at: "2026-12-07T12:00:00Z",
  time_class: "rapid",
  user_color: "white",
  result: "win",
  user_rating: 850,
  opponent_rating: 872,
  analysis_status: "none",
  analysis_error: null,
  opening: { eco: "B90", name: "Sicilian Defense: Najdorf Variation" },
  counts: null,
};

export function answerRepertoire(
  page: Page,
  data: unknown = repertoire,
  failing: () => boolean = () => false,
) {
  return answerApi(page, {
    "GET /repertoire": (_body, _token, url) =>
      failing()
        ? { status: 503, data: null, error: "service_unavailable" }
        : {
            data:
              url.searchParams.get("site") === "lichess"
                ? { ...repertoire, untagged_games: 0, white: [] }
                : data,
          },
    "GET /chess-accounts": {
      data: [
        { site: "chesscom", username: "rook_roller", last_synced_at: null },
      ],
    },
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: null },
    "GET /games": { data: [game], meta: gamesMeta() },
  });
}
