import { expect, test } from "vitest";
import { claimStrike, resetStrikeClock } from "./clock";
import { STRIKE_MS } from "./timing";

test("a strike is allowed once a second, however many ask", () => {
  expect(claimStrike(5000)).toBe(true);
  expect(claimStrike(5000 + STRIKE_MS.gap - 1)).toBe(false);
  expect(claimStrike(5000 + STRIKE_MS.gap)).toBe(true);
});

test("a refused strike does not push the next one back", () => {
  claimStrike(0);
  claimStrike(900);

  expect(claimStrike(STRIKE_MS.gap)).toBe(true);
});

test("the clock can be reset, as the tests do between runs", () => {
  claimStrike(100);
  expect(claimStrike(200)).toBe(false);

  resetStrikeClock();

  expect(claimStrike(200)).toBe(true);
});
