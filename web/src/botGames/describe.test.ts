import { expect, test } from "vitest";
import { aBotGame } from "@/test/botGamesServer";
import type { BotGame } from "@/lib/botGames";
import {
  describeBotGame,
  outcome,
  positionText,
  resultText,
  yourBotText,
  yourResult,
} from "./describe";

const game = aBotGame() as BotGame;
const NOW = new Date("2026-12-10T18:00:00Z");

test("the outcome is told from your bot's side", () => {
  expect(outcome({ ...game, your_color: "white", result: "white" })).toBe(
    "Your bot won",
  );
  expect(outcome({ ...game, your_color: "black", result: "white" })).toBe(
    "The goal bot won",
  );
  expect(outcome({ ...game, result: "draw" })).toBe("Draw");
  expect(outcome({ ...game, result: null })).toBeNull();
});

test.each([
  ["checkmate", "white", "Your bot won by checkmate."],
  ["stalemate", "draw", "Draw by stalemate."],
  ["repetition", "draw", "Draw because the same position came up five times."],
  [
    "fifty_moves",
    "draw",
    "Draw after 75 moves without a capture or a pawn move.",
  ],
  ["insufficient_material", "draw", "Draw by insufficient material."],
  ["move_cap", "draw", "Draw at the move cap of 300 half-moves."],
] as const)("an ending by %s reads as %s", (ending, result, text) => {
  expect(resultText({ ...game, ending, result })).toBe(text);
});

test("a game with no result has no result text", () => {
  expect(resultText({ ...game, result: null, ending: null })).toBeNull();
});

test("your bot is named by its rating until a shadow takes over", () => {
  expect(yourBotText(game)).toBe("a typical 850 player");
  expect(yourBotText({ ...game, your_source: "shadow" })).toBe(
    "fitted to your games",
  );
});

test.each([
  ["white", "white", "Your bot won"],
  ["white", "black", "Your bot lost"],
  ["black", "black", "Your bot won"],
  ["black", "white", "Your bot lost"],
  ["white", "draw", "Draw"],
  ["black", "draw", "Draw"],
] as const)(
  "your bot playing %s when %s came out ahead is %s",
  (your_color, result, text) => {
    expect(yourResult({ ...game, your_color, result })).toBe(text);
    expect(
      describeBotGame({ ...game, your_color, result }, NOW).startsWith(
        `${text} as ${your_color === "white" ? "White" : "Black"}, `,
      ),
    ).toBe(true);
  },
);

test("a game with no result has none for your bot either", () => {
  expect(yourResult({ ...game, result: null })).toBeNull();
});

test("a game is described by outcome, side, time control, ratings and day", () => {
  expect(describeBotGame({ ...game, result: "black" }, NOW)).toBe(
    "Your bot lost as White, Rapid, 850 vs 1000, Dec 10",
  );
  expect(
    describeBotGame(
      {
        ...game,
        status: "queued",
        result: null,
        ending: null,
        site: "lichess",
      },
      NOW,
    ),
  ).toBe("Bot game as White, Rapid, 850 vs 1000, Dec 10");
});

test("a position says whose move came last", () => {
  const sans = ["f3", "e5", "g4"];
  expect(positionText(sans, 0, game)).toBe("Starting position.");
  expect(positionText(sans, 1, game)).toBe("After move 1: your bot played f3.");
  expect(positionText(sans, 2, game)).toBe(
    "After move 1: the goal bot played e5.",
  );
  expect(positionText(sans, 3, { ...game, your_color: "black" })).toBe(
    "After move 2: the goal bot played g4.",
  );
});
