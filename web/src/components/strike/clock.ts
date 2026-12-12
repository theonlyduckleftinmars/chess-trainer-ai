import { STRIKE_MS } from "./timing";

let lastStrike = Number.NEGATIVE_INFINITY;

export function claimStrike(now: number = performance.now()) {
  if (now - lastStrike < STRIKE_MS.gap) return false;
  lastStrike = now;
  return true;
}

export function resetStrikeClock() {
  lastStrike = Number.NEGATIVE_INFINITY;
}
