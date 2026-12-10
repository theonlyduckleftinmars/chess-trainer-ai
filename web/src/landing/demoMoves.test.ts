import { Chess } from "chess.js";
import { expect, test } from "vitest";
import { DEMO_FEN, DEMO_GOALS, DEMO_MOVES } from "./demoMoves";

const UNTRAINED_HALF_MOVES = 10;

test("the demo position is White to play after Maia-2's untrained first 10 half-moves", () => {
  const chess = new Chess(DEMO_FEN);
  const fullMove = DEMO_FEN.split(" ")[5];

  expect(chess.turn()).toBe("w");
  expect(Number(fullMove) * 2 - 1).toBeGreaterThan(UNTRAINED_HALF_MOVES);
});

test.each(DEMO_GOALS)(
  "the stored moves for %i are legal in the demo position, with their own notation",
  (goal) => {
    const moves = DEMO_MOVES[goal];

    for (const { san, uci, pct } of moves) {
      const chess = new Chess(DEMO_FEN);
      const played = chess.move({
        from: uci.slice(0, 2),
        to: uci.slice(2, 4),
        promotion: uci.slice(4) || undefined,
      });
      expect(played.san).toBe(san);
      expect(Number.isInteger(pct)).toBe(true);
    }
    const chances = moves.map((move) => move.pct);
    expect(chances).toEqual(chances.toSorted((a, b) => b - a));
    expect(
      chances.reduce((sum, chance) => sum + chance, 0),
    ).toBeLessThanOrEqual(100);
    expect(new Set(moves.map((move) => move.uci)).size).toBe(moves.length);
  },
);

test("players of the three goals do not all most often play the same move", () => {
  const tops = DEMO_GOALS.map((goal) => DEMO_MOVES[goal][0].uci);

  expect(new Set(tops).size).toBe(DEMO_GOALS.length);
});
