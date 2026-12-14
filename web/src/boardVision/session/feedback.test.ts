import { describe, expect, test } from "vitest";
import { QUICK_MS } from "../mastery";
import { INTRO, missedFeedback, plain, rightFeedback } from "./feedback";

const QUICK = 1200;

describe("rightFeedback", () => {
  test("a quick right answer with no change in state says only Right.", () => {
    const feedback = rightFeedback(QUICK, "learning", "learning", "c4");

    expect(feedback.ok).toBe(true);
    expect(plain(feedback)).toBe("Right.");
  });

  test("a quick right answer that makes a square known says it moved up", () => {
    const feedback = rightFeedback(QUICK, "learning", "known", "c4");

    expect(plain(feedback)).toBe("Right. c4 moved up to known.");
    expect(feedback.parts).toEqual([
      "Right. ",
      { square: "c4" },
      " moved up to known.",
    ]);
  });

  test("a quick right answer that masters a square says it is mastered", () => {
    expect(plain(rightFeedback(QUICK, "known", "mastered", "c4"))).toBe(
      "Right. c4 mastered.",
    );
    expect(plain(rightFeedback(QUICK, "learning", "mastered", "c4"))).toBe(
      "Right. c4 mastered.",
    );
  });

  test("a square that was known or mastered already gets no news", () => {
    expect(plain(rightFeedback(QUICK, "known", "known", "c4"))).toBe("Right.");
    expect(plain(rightFeedback(QUICK, "mastered", "mastered", "c4"))).toBe(
      "Right.",
    );
  });

  test("a slow right answer shows the time to one decimal and says quick answers count", () => {
    expect(plain(rightFeedback(4200, "learning", "learning", "c4"))).toBe(
      "Right, 4.2 s. Quick answers count toward mastery.",
    );
  });

  test("an answer at exactly the quick limit is still quick, and one millisecond over is slow", () => {
    expect(plain(rightFeedback(QUICK_MS, "learning", "learning", "c4"))).toBe(
      "Right.",
    );
    expect(
      plain(rightFeedback(QUICK_MS + 1, "learning", "learning", "c4")),
    ).toBe("Right, 3.0 s. Quick answers count toward mastery.");
  });

  test("a slow answer says nothing about moving up, since it never does", () => {
    expect(plain(rightFeedback(5000, "learning", "known", "c4"))).toBe(
      "Right, 5.0 s. Quick answers count toward mastery.",
    );
  });
});

describe("missedFeedback", () => {
  test("a miss names the square and says it comes back", () => {
    const feedback = missedFeedback("c4", true);

    expect(feedback.ok).toBe(false);
    expect(plain(feedback)).toBe(
      "Missed. That was c4. It comes back in a moment.",
    );
    expect(feedback.parts).toContainEqual({ square: "c4" });
  });

  test("a miss in a mixed session does not promise it comes back", () => {
    expect(plain(missedFeedback("c4", false))).toBe("Missed. That was c4.");
  });
});

test("the first line asks for no speed and shows no check", () => {
  expect(INTRO.ok).toBe(false);
  expect(plain(INTRO)).toBe(
    "Answer at your pace. Quick answers, about 3 seconds, count toward mastery.",
  );
});
