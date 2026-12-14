import { describe, expect, test } from "vitest";
import {
  newProgress,
  SESSION_SIZE,
  SQUARE_STEP_IDS,
  SQUARES,
} from "../mastery";
import { isMixed, isSquareSession, startQueue } from "./queues";

function sequence(...values: number[]) {
  let at = 0;
  return () => values[at++ % values.length]!;
}

describe("startQueue", () => {
  test("a step gets the queue the mastery model builds for it", () => {
    const queue = startQueue("fb", newProgress(0), 0, sequence(0.2, 0.7, 0.4));

    expect(queue).toHaveLength(SESSION_SIZE);
    expect(queue.every((prompt) => prompt.step === "fb")).toBe(true);
  });

  test.each(["check", "mix"] as const)(
    "%s is twenty squares from all four square steps",
    (session) => {
      const queue = startQueue(session, newProgress(0), 0);

      expect(queue).toHaveLength(SESSION_SIZE);
      for (const prompt of queue) {
        expect(SQUARE_STEP_IDS).toContain(prompt.step);
        expect(SQUARES).toContain(prompt.item);
      }
    },
  );

  test("a mixed queue can reach every step and every square", () => {
    const first = startQueue("mix", newProgress(0), 0, () => 0)[0];
    const last = startQueue("mix", newProgress(0), 0, () => 0.999999)[0];

    expect(first).toEqual({ step: "fw", item: "a1" });
    expect(last).toEqual({ step: "nb", item: "h8" });
  });
});

test("only the check and practice are mixed", () => {
  expect(isMixed("check")).toBe(true);
  expect(isMixed("mix")).toBe(true);
  for (const id of SQUARE_STEP_IDS) expect(isMixed(id)).toBe(false);
});

test("every session but Play the move is a square session", () => {
  expect(isSquareSession("play")).toBe(false);
  for (const id of ["fw", "nw", "fb", "nb", "check", "mix"] as const) {
    expect(isSquareSession(id)).toBe(true);
  }
});
