import { expect, type Page } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";
import { MOVE_LIST_KEY } from "./storage";

export const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
export const ITALIAN =
  "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4";
export const AFTER_E4 =
  "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1";
export const FACING_PAWNS = "4k3/8/8/3pp3/3PP3/8/8/4K3 w - - 0 1";
export const PROMOTING_CAPTURES = "1rr1k3/P7/8/8/8/8/8/4K3 w - - 0 1";

const id = (n: number) =>
  `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

export const gameIds = [id(1), id(2), id(3)];

export function aPuzzle(overrides: Record<string, unknown> = {}) {
  return {
    game_id: gameIds[0],
    half_move: 7,
    site: "lichess",
    time_class: "blitz",
    played_at: "2026-12-03T18:00:00Z",
    your_color: "white",
    severity: "blunder",
    type: "left_piece",
    phase: "opening",
    fen: ITALIAN,
    previous_move: "f8c5",
    previous_san: "Bc5",
    hint_square: "d2",
    hint_piece: "pawn",
    repeat: false,
    ...overrides,
  };
}

export function aBlackPuzzle(overrides: Record<string, unknown> = {}) {
  return aPuzzle({
    game_id: gameIds[1],
    half_move: 2,
    your_color: "black",
    severity: "mistake",
    type: "other",
    fen: AFTER_E4,
    previous_move: "e2e4",
    previous_san: "e4",
    hint_square: "e7",
    ...overrides,
  });
}

export function aBatch(
  puzzles: unknown[] = [aPuzzle(), aBlackPuzzle()],
  overrides: Record<string, unknown> = {},
) {
  return {
    puzzles,
    due: 0,
    new: puzzles.length,
    next_due_at: null,
    games: 37,
    ...overrides,
  };
}

export const answer = {
  best_move: "d2d3",
  best_san: "d3",
  game_move: "f3e5",
  game_san: "Nxe5",
  game_chance_after: 31.4,
  explanation:
    "Nxe5 left the knight where the queen could take it, and your opponent took it for nothing in return.",
  human_moves: [
    { san: "Nxe5", uci: "f3e5", pct: 41 },
    { san: "d3", uci: "d2d3", pct: 22 },
  ],
  human_rating: 1000,
};

const checked = {
  reason: null,
  chance_before: 62.3,
  chance_after: 62.3,
  reply: null,
  answer: null,
};

export const solved = { ...checked, result: "solved", answer };
export const revealed = {
  ...checked,
  result: "revealed",
  chance_after: null,
  answer,
};
export const wrong = {
  ...checked,
  result: "not_good",
  chance_after: 40.2,
  reply: "Qxe5+",
};
export const notChecked = (reason: string) => ({
  ...checked,
  result: "not_checked",
  reason,
  chance_after: null,
});

const goal = {
  site: "lichess",
  time_class: "blitz",
  current_rating: 850,
  goal_rating: 1000,
};

type Answers = Parameters<typeof answerApi>[1];

export async function openPuzzles(
  page: Page,
  {
    batches = [aBatch()],
    attempt = { data: solved },
    width = 1280,
    height = 900,
    delayMs = 0,
    list = true,
    extra = {},
  }: {
    batches?: unknown[];
    attempt?: Answers[string];
    width?: number;
    height?: number;
    delayMs?: number;
    list?: boolean;
    extra?: Answers;
  } = {},
) {
  await page.setViewportSize({ width, height });
  if (list) {
    await page.addInitScript(
      (key) => localStorage.setItem(key, "on"),
      MOVE_LIST_KEY,
    );
  }
  let read = 0;
  const calls = await answerApi(
    page,
    {
      "GET /puzzles": () => ({
        data: batches[Math.min(read++, batches.length - 1)],
      }),
      "POST /puzzles/attempts": attempt,
      "GET /chess-accounts": { data: [] },
      "GET /goals": { data: [goal] },
      ...extra,
    },
    { delayMs },
  );
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  const response = await page.goto("/puzzles");
  return { calls, response };
}

export async function showFirstPuzzle(page: Page) {
  await expect(
    page.getByRole("heading", { level: 2, name: /^Puzzle 1 of/ }),
  ).toBeVisible();
  const plate = page.getByRole("img", { name: /^Chess board\./ });
  await expect(plate).toBeVisible();
  await expect(page.locator("[data-tap]")).toHaveCount(64);
  await page.evaluate(() => document.fonts.ready);
  await plate.evaluate((node) => {
    const bar = document.querySelector("nav[data-tab-bar]");
    if (!bar?.checkVisibility()) return;
    const hidden =
      node.getBoundingClientRect().bottom - bar.getBoundingClientRect().top;
    if (hidden > 0) scrollBy(0, hidden);
  });
  return plate;
}

export const attemptBodies = (calls: { key: string; body: unknown }[]) =>
  calls
    .filter((call) => call.key === "POST /puzzles/attempts")
    .map((call) => call.body as { move: string | null; wrong_tries: number });

export const animationsDone = (page: Page) =>
  page.evaluate(() =>
    Promise.allSettled(
      document
        .getAnimations()
        .filter(
          (animation) =>
            animation.effect?.getComputedTiming().endTime !== Infinity,
        )
        .map((animation) => animation.finished),
    ),
  );
