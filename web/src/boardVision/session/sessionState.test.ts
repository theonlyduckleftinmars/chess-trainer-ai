import { describe, expect, test } from "vitest";
import {
  newProgress,
  REQUEUE_GAP,
  SESSION_SIZE,
  SQUARES,
  type Prompt,
} from "../mastery";
import { INTRO, missedFeedback, plain, rightFeedback } from "./feedback";
import type { SquareSessionId } from "./queues";
import {
  describe as sayPrompt,
  isFinished,
  promptOf,
  sessionReducer,
  startSession,
  type SessionState,
} from "./sessionState";

const progress = newProgress(0);
const queueOf = (step: Prompt["step"]): Prompt[] =>
  SQUARES.slice(0, SESSION_SIZE).map((item) => ({ step, item }));

function begin(
  session: SquareSessionId = "fw",
  queue: readonly Prompt[] = queueOf("fw"),
) {
  return startSession(session, queue, progress);
}

const right = (state: SessionState, picked?: string) =>
  sessionReducer(state, {
    type: "right",
    picked: picked ?? promptOf(state)!.item,
    progress,
    feedback: rightFeedback(900, "learning", "learning", promptOf(state)!.item),
  });

const missed = (state: SessionState, picked = "h8") =>
  sessionReducer(state, {
    type: "missed",
    picked,
    progress,
    feedback: missedFeedback(
      promptOf(state)!.item,
      state.session !== "check" && state.session !== "mix",
    ),
  });

describe("starting", () => {
  test("a Find session starts on its first prompt and says it", () => {
    const state = begin();

    expect(state.index).toBe(0);
    expect(state.say).toBe("Find a1, 1 of 20.");
    expect(plain(state.feedback)).toBe(
      "Answer at your pace. Quick answers, about 3 seconds, count toward mastery.",
    );
    expect(isFinished(state)).toBe(false);
  });

  test("a Name session says to name the marked square without naming it", () => {
    const state = begin("nw", queueOf("nw"));

    expect(state.say).toBe("Name the marked square, 1 of 20.");
  });

  test("two Name prompts never share the same words, so each one is announced", () => {
    const first = begin("nw", queueOf("nw"));
    const second = right(first);

    expect(second.say).toBe("Right. Name the marked square, 2 of 20.");
    expect(second.say).not.toBe(first.say);
  });
});

describe("a right answer", () => {
  test("moves to the next prompt, counts, and announces the feedback with the next prompt", () => {
    const state = right(begin());

    expect(state.index).toBe(1);
    expect(state.right).toBe(1);
    expect(state.answered).toBe(1);
    expect(state.say).toBe("Right. Find a2, 2 of 20.");
    expect(state.touched).toEqual([{ step: "fw", item: "a1" }]);
    expect(state.miss).toBeNull();
  });

  test("blinks the square that was picked in Find, but not in Name", () => {
    expect(right(begin(), "a1").blink).toBe("a1");
    expect(right(begin("nw", queueOf("nw")), "a1").blink).toBeNull();
  });

  test("clears what was typed", () => {
    const typed = sessionReducer(begin("nw", queueOf("nw")), {
      type: "typed",
      value: "a1",
    });

    expect(right(typed).typed).toBe("");
  });

  test("the last answer finishes the session and announces only the feedback", () => {
    let state = begin();
    for (let at = 0; at < SESSION_SIZE; at += 1) state = right(state);

    expect(isFinished(state)).toBe(true);
    expect(promptOf(state)).toBeUndefined();
    expect(state.say).toBe("Right.");
    expect(state.right).toBe(SESSION_SIZE);
  });

  test("nothing happens after the session is over", () => {
    let state = begin();
    for (let at = 0; at < SESSION_SIZE; at += 1) state = right(state);

    const answer = { picked: "a1", progress, feedback: INTRO };
    expect(sessionReducer(state, { type: "right", ...answer })).toBe(state);
    expect(sessionReducer(state, { type: "missed", ...answer })).toBe(state);
  });

  test("a prompt answered twice is listed once as touched", () => {
    const queue = [...queueOf("fw")];
    queue[3] = queue[0]!;
    let state = begin("fw", queue);
    for (let at = 0; at < 4; at += 1) state = right(state);

    expect(state.touched.filter((prompt) => prompt.item === "a1")).toHaveLength(
      1,
    );
    expect(state.answered).toBe(4);
  });
});

describe("a miss", () => {
  test("holds the prompt, records the pick, and does not announce the miss yet", () => {
    const before = begin();
    const state = missed(before, "b5");

    expect(state.index).toBe(0);
    expect(state.miss).toEqual({ picked: "b5" });
    expect(state.answered).toBe(1);
    expect(state.right).toBe(0);
    expect(state.missed).toEqual([{ step: "fw", item: "a1" }]);
    expect(state.say).toBe(before.say);
    expect(plain(state.feedback)).toBe(
      "Missed. That was a1. It comes back in a moment.",
    );
  });

  test("puts the square back in the queue three prompts later", () => {
    const state = missed(begin());

    expect(state.queue).toHaveLength(SESSION_SIZE);
    expect(state.queue[REQUEUE_GAP]).toEqual({ step: "fw", item: "a1" });
    expect(state.queue[0]).toEqual({ step: "fw", item: "a1" });
    expect(state.queue[REQUEUE_GAP + 1]).toEqual({ step: "fw", item: "a4" });
  });

  test("in a mixed session the queue stays as it was", () => {
    const queue = queueOf("fw");
    const state = missed(begin("check", queue));

    expect(state.queue).toEqual(queue);
  });

  test("a miss on the last prompts does not push the queue past its size", () => {
    let state = begin();
    for (let at = 0; at < SESSION_SIZE - 1; at += 1) state = right(state);

    const last = missed(state);

    expect(last.queue).toEqual(state.queue);
  });

  test("the same square missed twice is listed once", () => {
    let state = missed(begin());
    state = sessionReducer(state, { type: "advance" });
    for (let at = 0; at < REQUEUE_GAP - 1; at += 1) state = right(state);

    expect(promptOf(state)).toEqual({ step: "fw", item: "a1" });
    state = missed(state);

    expect(state.missed).toHaveLength(1);
    expect(state.answered).toBe(1 + REQUEUE_GAP);
  });

  test("typing is ignored while the miss is shown", () => {
    const state = sessionReducer(missed(begin("nw", queueOf("nw"))), {
      type: "typed",
      value: "zz",
    });

    expect(state.typed).toBe("");
  });

  test("advancing leaves the miss, moves on, and announces the miss with the next prompt", () => {
    const state = sessionReducer(missed(begin()), { type: "advance" });

    expect(state.miss).toBeNull();
    expect(state.index).toBe(1);
    expect(state.say).toBe(
      "Missed. That was a1. It comes back in a moment. Find a2, 2 of 20.",
    );
  });
});

test("the blink ends when it is told to", () => {
  const state = right(begin(), "a1");

  expect(sessionReducer(state, { type: "unblink" }).blink).toBeNull();
});

test("typing is kept until the answer is judged", () => {
  const state = sessionReducer(begin("nw", queueOf("nw")), {
    type: "typed",
    value: "g",
  });

  expect(state.typed).toBe("g");
});

test("the words for a prompt count from one", () => {
  expect(sayPrompt({ step: "fb", item: "c7" }, 4, 20)).toBe(
    "Find c7, 5 of 20.",
  );
  expect(sayPrompt({ step: "nb", item: "c7" }, 4, 20)).toBe(
    "Name the marked square, 5 of 20.",
  );
});
