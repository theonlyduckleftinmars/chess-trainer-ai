import type { Page } from "@playwright/test";
import { answerApi } from "./fakeApi";

const id = (n: number) =>
  `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

const goal = {
  site: "chesscom",
  time_class: "rapid",
  current_rating: 850,
  goal_rating: 1000,
};

const typeRow = {
  type: "left_piece",
  flagged: { inaccuracy: 4, mistake: 6, blunder: 3 },
  also_at_goal: 2,
  rare_at_goal: 8,
  unknown_at_goal: 3,
  examples: [
    { game_id: id(1), half_move: 27 },
    { game_id: id(2), half_move: 14 },
    { game_id: id(3), half_move: 61 },
  ],
};

export const weaknesses = {
  games: 37,
  phases: [
    {
      phase: "opening",
      your_moves: 360,
      flagged: { inaccuracy: 2, mistake: 1, blunder: 0 },
    },
    {
      phase: "middlegame",
      your_moves: 744,
      flagged: { inaccuracy: 9, mistake: 12, blunder: 5 },
    },
    {
      phase: "endgame",
      your_moves: 0,
      flagged: { inaccuracy: 0, mistake: 0, blunder: 0 },
    },
  ],
  types: [
    typeRow,
    {
      ...typeRow,
      type: "missed_mate",
      flagged: { inaccuracy: 0, mistake: 1, blunder: 2 },
      also_at_goal: 0,
      rare_at_goal: 3,
      unknown_at_goal: 0,
      examples: [{ game_id: id(4), half_move: 40 }],
    },
    {
      ...typeRow,
      type: "other",
      flagged: { inaccuracy: 7, mistake: 0, blunder: 0 },
      also_at_goal: 7,
      rare_at_goal: 0,
      unknown_at_goal: 0,
    },
  ],
  goals: [goal],
};

export const widest = {
  ...weaknesses,
  games: 100,
  phases: weaknesses.phases.map((row) => ({
    ...row,
    your_moves: 99999,
    flagged: { inaccuracy: 888, mistake: 888, blunder: 888 },
  })),
  types: weaknesses.types.map((row) => ({
    ...row,
    flagged: { inaccuracy: 888, mistake: 888, blunder: 888 },
    also_at_goal: 888,
    rare_at_goal: 888,
    unknown_at_goal: 888,
  })),
  goals: [
    goal,
    { ...goal, site: "lichess", time_class: "correspondence" },
    { ...goal, site: "lichess", time_class: "classical" },
  ],
};

export const noGoal = { ...weaknesses, goals: [] };

export const nothingFlagged = {
  ...weaknesses,
  games: 3,
  types: [],
  phases: weaknesses.phases.map((row) => ({
    ...row,
    flagged: { inaccuracy: 0, mistake: 0, blunder: 0 },
  })),
};

export const noReviewedGames = { ...nothingFlagged, games: 0, goals: [] };

export const reviewedGameIds = [id(1), id(2), id(3), id(4)];

export function answerWeaknesses(
  page: Page,
  data: unknown = weaknesses,
  options: { delayMs?: number; failing?: () => boolean } = {},
) {
  return answerApi(
    page,
    {
      "GET /weaknesses": (_body, _token, url) =>
        options.failing?.()
          ? { status: 503, data: null, error: "service_unavailable" }
          : {
              data:
                url.searchParams.get("site") === "lichess"
                  ? noReviewedGames
                  : data,
            },
      "GET /chess-accounts": { data: [] },
      "GET /goals": { data: [goal] },
    },
    { delayMs: options.delayMs },
  );
}
