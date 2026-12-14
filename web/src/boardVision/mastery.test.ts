import { describe, expect, test } from "vitest";
import {
  allMastered,
  applyAnswer,
  buildQueue,
  CHECK_EVERY_DAYS,
  currentStep,
  dayNumber,
  dueItems,
  itemsOf,
  kindOf,
  newItem,
  newProgress,
  next,
  QUICK_MS,
  requeue,
  sessionAfter,
  SESSION_SIZE,
  SESSION_IDS,
  sessionOpen,
  SQUARES,
  stepBefore,
  stepDone,
  stepStatus,
  STEP_IDS,
  tally,
  WORKING_SET,
  type Item,
  type MasteryState,
  type Progress,
  type StepId,
} from "./mastery";

const QUICK = 900;
const SLOW = QUICK_MS + 1;

function item(state: MasteryState, run: number, days: number[], due = 0): Item {
  return {
    state,
    run,
    runDays: days.length,
    lastDay: days.at(-1) ?? null,
    due,
  };
}

function withTable(
  progress: Progress,
  id: StepId,
  table: Record<string, Item>,
): Progress {
  return {
    ...progress,
    steps: { ...progress.steps, [id]: { ...progress.steps[id], ...table } },
  };
}

function masteredAll(id: StepId, due = 99): Record<string, Item> {
  return Object.fromEntries(
    itemsOf(id).map((key) => [key, item("mastered", 3, [1, 2], due)]),
  );
}

function sequence(...values: number[]) {
  let at = 0;
  return () => values[at++ % values.length]!;
}

function lcg(seed: number) {
  let state = seed;
  return () => {
    state = (state * 16807) % 2147483647;
    return state / 2147483647;
  };
}

describe("next", () => {
  test("a quick right answer on a new item starts a run of one and moves it to learning", () => {
    expect(next(newItem, true, QUICK, 10)).toEqual({
      state: "learning",
      run: 1,
      runDays: 1,
      lastDay: 10,
      due: 10,
    });
  });

  test("three quick right answers in a row on one day make it known, due the next day", () => {
    let current = newItem;
    for (let step = 0; step < 3; step += 1) {
      current = next(current, true, QUICK, 10);
    }

    expect(current).toEqual({
      state: "known",
      run: 3,
      runDays: 1,
      lastDay: 10,
      due: 11,
    });
  });

  test("a run of two is still learning, and due now", () => {
    const twice = next(next(newItem, true, QUICK, 10), true, QUICK, 10);

    expect(twice).toMatchObject({ state: "learning", run: 2, due: 10 });
  });

  test("a run of three that reaches a second day is mastered, due in 21 days", () => {
    const known = item("known", 3, [10], 11);

    expect(next(known, true, QUICK, 11)).toEqual({
      state: "mastered",
      run: 3,
      runDays: 2,
      lastDay: 11,
      due: 11 + 21,
    });
  });

  test("the second day can complete the run: two on day one, one on day two", () => {
    let current = newItem;
    current = next(current, true, QUICK, 5);
    current = next(current, true, QUICK, 5);
    current = next(current, true, QUICK, 6);

    expect(current).toEqual({
      state: "mastered",
      run: 3,
      runDays: 2,
      lastDay: 6,
      due: 6 + 21,
    });
  });

  test("a second quick answer on the same day does not add the day twice", () => {
    const once = next(newItem, true, QUICK, 3);

    expect(next(once, true, QUICK, 3).runDays).toBe(1);
  });

  test("an answer of exactly 3 seconds is quick, and one a millisecond over is slow", () => {
    expect(next(newItem, true, QUICK_MS, 1).run).toBe(1);
    expect(next(newItem, true, QUICK_MS + 1, 1).run).toBe(0);
  });

  test("a slow right answer on a new item only moves it to learning", () => {
    expect(next(newItem, true, SLOW, 4)).toEqual({
      state: "learning",
      run: 0,
      runDays: 0,
      lastDay: null,
      due: 4,
    });
  });

  test.each([
    ["learning", item("learning", 2, [4], 4)],
    ["known", item("known", 3, [4], 5)],
    ["mastered", item("mastered", 3, [1, 4], 25)],
  ])("a slow right answer leaves a %s item exactly as it was", (_, before) => {
    expect(next(before, true, SLOW, 5)).toBe(before);
  });

  test.each([
    ["new", newItem],
    ["learning", item("learning", 2, [4], 4)],
    ["known", item("known", 3, [4], 5)],
    ["mastered", item("mastered", 3, [1, 4], 25)],
  ])(
    "a miss on a %s item sends it to learning with no run, due now",
    (_, before) => {
      expect(next(before, false, QUICK, 7)).toEqual({
        state: "learning",
        run: 0,
        runDays: 0,
        lastDay: null,
        due: 7,
      });
    },
  );

  test("a miss after two right answers starts the count again", () => {
    let current = next(next(newItem, true, QUICK, 2), true, QUICK, 2);
    current = next(current, false, QUICK, 2);
    current = next(current, true, QUICK, 3);

    expect(current).toMatchObject({
      state: "learning",
      run: 1,
      runDays: 1,
      lastDay: 3,
    });
  });

  test("a slow answer inside a run neither adds to it nor ends it", () => {
    let current = next(next(newItem, true, QUICK, 2), true, QUICK, 2);
    current = next(current, true, SLOW, 2);
    current = next(current, true, QUICK, 2);

    expect(current).toMatchObject({ state: "known", run: 3 });
  });

  test("a fourth quick answer keeps the run and the days at 3, and a day that is not later adds no day", () => {
    let current = next(
      next(next(newItem, true, QUICK, 1), true, QUICK, 2),
      true,
      QUICK,
      3,
    );
    current = next(current, true, QUICK, 4);
    expect(current).toMatchObject({
      state: "mastered",
      run: 3,
      runDays: 3,
      lastDay: 4,
    });

    const early = next(next(newItem, true, QUICK, 5), true, QUICK, 4);
    expect(early).toMatchObject({ run: 2, runDays: 1, lastDay: 5 });
  });

  test("it never changes the item it is given", () => {
    const before = item("known", 3, [10], 11);
    const copy = structuredClone(before);

    next(before, true, QUICK, 11);
    next(before, false, QUICK, 11);

    expect(before).toEqual(copy);
  });
});

describe("steps and items", () => {
  test.each(["fw", "nw", "fb", "nb"] as const)(
    "%s has 64 squares, each named by a file and a rank",
    (id) => {
      expect(itemsOf(id)).toHaveLength(64);
      expect(new Set(itemsOf(id)).size).toBe(64);
      expect(itemsOf(id).every((square) => /^[a-h][1-8]$/.test(square))).toBe(
        true,
      );
    },
  );

  test("play has the five kinds of move", () => {
    expect(itemsOf("play")).toEqual([
      "pawn",
      "piece",
      "capture",
      "castle",
      "check",
    ]);
  });

  test("a new progress has every item new and the check 21 days away", () => {
    const progress = newProgress(100);

    expect(progress.checkAt).toBe(100 + CHECK_EVERY_DAYS);
    for (const id of STEP_IDS) {
      expect(Object.keys(progress.steps[id])).toEqual([...itemsOf(id)]);
      expect(tally(progress.steps[id]).new).toBe(itemsOf(id).length);
    }
  });

  test("tally counts each state", () => {
    const table = {
      a1: item("mastered", 3, [1, 2]),
      a2: item("mastered", 3, [1, 2]),
      a3: item("known", 3, [2]),
      a4: item("learning", 1, [2]),
      a5: newItem,
    };

    expect(tally(table)).toEqual({
      new: 1,
      learning: 1,
      known: 1,
      mastered: 2,
    });
  });
});

describe("the path", () => {
  test("a new progress is on the first step, with the rest locked", () => {
    const progress = newProgress(0);

    expect(currentStep(progress)).toBe("fw");
    expect(STEP_IDS.map((id) => stepStatus(progress, id))).toEqual([
      "current",
      "locked",
      "locked",
      "locked",
      "locked",
    ]);
  });

  test("a step is done only when every one of its items is mastered", () => {
    const almost = withTable(newProgress(0), "fw", {
      ...masteredAll("fw"),
      h8: item("known", 3, [1], 2),
    });

    expect(stepDone(almost, "fw")).toBe(false);
    expect(
      stepDone(withTable(newProgress(0), "fw", masteredAll("fw")), "fw"),
    ).toBe(true);
  });

  test("the next step opens only after the one before it is done, in strict order", () => {
    const fwOnly = withTable(newProgress(0), "fw", masteredAll("fw"));

    expect(currentStep(fwOnly)).toBe("nw");
    expect(STEP_IDS.map((id) => stepStatus(fwOnly, id))).toEqual([
      "done",
      "current",
      "locked",
      "locked",
      "locked",
    ]);
  });

  test("mastering a later step first does not skip an earlier one", () => {
    const backwards = withTable(newProgress(0), "nb", masteredAll("nb"));

    expect(currentStep(backwards)).toBe("fw");
    expect(stepStatus(backwards, "nb")).toBe("done");
    expect(stepDone(backwards, "nb")).toBe(true);
  });

  test("with every step mastered there is no current step and every step is done", () => {
    const everything = STEP_IDS.reduce(
      (progress, id) => withTable(progress, id, masteredAll(id)),
      newProgress(0),
    );

    expect(currentStep(everything)).toBeNull();
    expect(allMastered(everything)).toBe(true);
    expect(STEP_IDS.map((id) => stepStatus(everything, id))).toEqual(
      STEP_IDS.map(() => "done"),
    );
  });
});

describe("sessionOpen", () => {
  const fwOnly = withTable(newProgress(0), "fw", masteredAll("fw"));
  const everything = STEP_IDS.reduce(
    (progress, id) => withTable(progress, id, masteredAll(id)),
    newProgress(0),
  );
  const open = (progress: Progress, today = 0) =>
    SESSION_IDS.filter((id) => sessionOpen(progress, id, today));

  test("a new learner can open only the first step", () => {
    expect(open(newProgress(0))).toEqual(["fw"]);
  });

  test("a step opens with the ones before it, and never the ones after", () => {
    expect(open(fwOnly)).toEqual(["fw", "nw"]);
  });

  test("a step with an answer in it stays open, as on the server, even when an earlier one is not mastered", () => {
    const backwards = withTable(newProgress(0), "nb", masteredAll("nb"));

    expect(open(backwards)).toEqual(["fw", "nb"]);
    expect(
      open(withTable(fwOnly, "fw", { a1: item("learning", 0, []) })),
    ).toEqual(["fw"]);
  });

  test("one answer is enough to open a step that nothing before it has unlocked", () => {
    const started = withTable(newProgress(0), "fb", {
      h8: item("learning", 1, [1]),
    });

    expect(sessionOpen(started, "fb", 0)).toBe(true);
    expect(sessionOpen(started, "nb", 0)).toBe(false);
    expect(stepStatus(started, "fb")).toBe("open");
    expect(stepStatus(started, "nb")).toBe("locked");
  });

  test("the practice mix opens with everything mastered, and the check only once it is due", () => {
    const early = { ...everything, checkAt: 5 };

    expect(open(early, 4)).toEqual([...STEP_IDS, "mix"]);
    expect(open(early, 5)).toEqual(SESSION_IDS);
    expect(open(early, 6)).toEqual(SESSION_IDS);
  });

  test("the mix and the check stay shut until the last step is mastered", () => {
    const almost = withTable(everything, "play", {
      ...masteredAll("play"),
      pawn: newItem,
    });

    expect(open({ ...almost, checkAt: 0 }, 9)).toEqual([
      "fw",
      "nw",
      "fb",
      "nb",
      "play",
    ]);
  });
});

describe("sessionAfter", () => {
  const fwOnly = withTable(newProgress(0), "fw", masteredAll("fw"));
  const everything = STEP_IDS.reduce(
    (progress, id) => withTable(progress, id, masteredAll(id)),
    newProgress(0),
  );

  test("a session that is open stays what it is", () => {
    expect(sessionAfter(fwOnly, "nw", 0)).toBe("nw");
    expect(sessionAfter(fwOnly, "fw", 0)).toBe("fw");
    expect(sessionAfter(everything, "mix", 0)).toBe("mix");
  });

  test("a practice that a miss has just closed leads to the step that is current", () => {
    const missed = withTable(everything, "fb", {
      ...masteredAll("fb"),
      c4: item("learning", 0, []),
    });

    expect(sessionAfter(missed, "mix", 0)).toBe("fb");
    expect(sessionAfter(newProgress(0), "mix", 0)).toBe("fw");
  });
});

describe("stepBefore", () => {
  test("a step opens after the one before it, counted from 1", () => {
    expect(stepBefore("nw")).toMatchObject({ number: 1, step: { id: "fw" } });
    expect(stepBefore("nb")).toMatchObject({ number: 3, step: { id: "fb" } });
    expect(stepBefore("play")).toMatchObject({ number: 4, step: { id: "nb" } });
  });

  test("the practice mix and the check open after the last step", () => {
    expect(stepBefore("mix")).toMatchObject({
      number: 5,
      step: { id: "play" },
    });
    expect(stepBefore("check")).toMatchObject({
      number: 5,
      step: { id: "play" },
    });
  });
});

describe("dueItems", () => {
  const table = {
    a1: item("known", 3, [4], 5),
    a2: item("known", 3, [4], 6),
    b1: item("mastered", 3, [1, 4], 25),
    b2: item("mastered", 3, [1, 4], 5),
    c1: item("learning", 1, [5], 0),
    c2: newItem,
  };
  const progress = withTable(newProgress(0), "fw", table);

  test("lists the known and mastered items whose day has come, in order", () => {
    expect(dueItems(progress, "fw", 5)).toEqual(["a1", "b2"]);
  });

  test("grows as days pass", () => {
    expect(dueItems(progress, "fw", 6)).toEqual(["a1", "a2", "b2"]);
    expect(dueItems(progress, "fw", 25)).toEqual(["a1", "a2", "b1", "b2"]);
  });

  test("never lists a learning or new item", () => {
    expect(dueItems(progress, "fw", 1000)).not.toContain("c1");
    expect(dueItems(progress, "fw", 1000)).not.toContain("c2");
  });

  test("names the kind of move on the play step", () => {
    const played = withTable(newProgress(0), "play", {
      piece: item("known", 3, [1], 2),
    });

    expect(dueItems(played, "play", 2)).toEqual(["piece"]);
  });
});

describe("applyAnswer", () => {
  test("returns a new progress and leaves the old one alone", () => {
    const before = newProgress(0);

    const after = applyAnswer(before, "fw", "e4", true, QUICK, 0);

    expect(after).not.toBe(before);
    expect(before.steps.fw.e4).toBe(newItem);
    expect(after.steps.fw.e4).toMatchObject({ state: "learning", run: 1 });
    expect(after.steps.nw).toBe(before.steps.nw);
  });

  test("refuses an item that is not in the step", () => {
    expect(() =>
      applyAnswer(newProgress(0), "fw", "z9", true, QUICK, 0),
    ).toThrow(RangeError);
    expect(() =>
      applyAnswer(newProgress(0), "play", "e4", true, QUICK, 0),
    ).toThrow(RangeError);
  });

  test("the last mastered item schedules the first check 21 days out", () => {
    const everything = STEP_IDS.reduce(
      (progress, id) => withTable(progress, id, masteredAll(id)),
      newProgress(0),
    );
    const almost = withTable(everything, "play", {
      check: item("known", 3, [40], 41),
    });
    expect(allMastered(almost)).toBe(false);

    const done = applyAnswer(almost, "play", "check", true, QUICK, 41);

    expect(allMastered(done)).toBe(true);
    expect(done.checkAt).toBe(41 + CHECK_EVERY_DAYS);
  });

  test("a miss on a mastered item takes its step out of done, and the path back to it", () => {
    const first = withTable(newProgress(0), "fw", masteredAll("fw"));
    expect(currentStep(first)).toBe("nw");

    const forgotten = applyAnswer(first, "fw", "d4", false, QUICK, 30);

    expect(currentStep(forgotten)).toBe("fw");
    expect(forgotten.steps.fw.d4).toMatchObject({ state: "learning", due: 30 });
  });
});

describe("the check", () => {
  test("every answer while everything is mastered moves the check a full interval from that day", () => {
    const everything = STEP_IDS.reduce(
      (progress, id) => withTable(progress, id, masteredAll(id)),
      { ...newProgress(0), checkAt: 3 },
    );

    const after = applyAnswer(everything, "fw", "a1", true, QUICK, 40);

    expect(after.checkAt).toBe(40 + CHECK_EVERY_DAYS);
    expect(everything.checkAt).toBe(3);
  });

  test("a miss that takes a square out of mastered leaves the check alone", () => {
    const everything = STEP_IDS.reduce(
      (progress, id) => withTable(progress, id, masteredAll(id)),
      { ...newProgress(0), checkAt: 3 },
    );

    expect(applyAnswer(everything, "fw", "a1", false, QUICK, 40).checkAt).toBe(
      3,
    );
  });
});

describe("kindOf", () => {
  test.each([
    ["e4", "pawn"],
    ["exd5", "capture"],
    ["Nf3", "piece"],
    ["Qxd5", "capture"],
    ["Bb5+", "check"],
    ["Bxd7+", "check"],
    ["Qxf7#", "check"],
    ["O-O", "castle"],
    ["O-O-O", "castle"],
    ["O-O+", "castle"],
    ["e8=Q", "pawn"],
    ["exd8=Q+", "check"],
    ["Rae1", "piece"],
  ])("%s is a %s move", (san, kind) => {
    expect(kindOf(san)).toBe(kind);
  });
});

describe("buildQueue", () => {
  const today = 50;
  const half = (id: "fw" | "fb") => {
    const learning = Object.fromEntries(
      SQUARES.slice(0, 30).map((square) => [
        square,
        item("learning", 1, [today]),
      ]),
    );
    const mastered = Object.fromEntries(
      SQUARES.slice(30).map((square) => [
        square,
        item("mastered", 3, [1, 2], today + 10),
      ]),
    );
    return withTable(newProgress(today), id, { ...learning, ...mastered });
  };

  test("is 20 prompts for the step, each naming a real square", () => {
    const queue = buildQueue(newProgress(today), "fw", today, lcg(1));

    expect(queue).toHaveLength(SESSION_SIZE);
    expect(queue.every((prompt) => prompt.step === "fw")).toBe(true);
    expect(queue.every((prompt) => SQUARES.includes(prompt.item))).toBe(true);
  });

  test("never asks the same square twice in a row", () => {
    for (let seed = 1; seed <= 25; seed += 1) {
      const queue = buildQueue(newProgress(today), "fw", today, lcg(seed));
      const clashes = queue.filter(
        (prompt, at) => at > 0 && prompt.item === queue[at - 1]!.item,
      );

      expect(clashes).toEqual([]);
    }
  });

  test("on a fresh step it draws on the 7 squares nearest White, so they repeat", () => {
    const queue = buildQueue(newProgress(today), "fw", today, lcg(3));
    const rank1 = SQUARES.filter((square) => square.endsWith("1"));

    expect(new Set(queue.map((prompt) => prompt.item)).size).toBeGreaterThan(
      WORKING_SET - 1,
    );
    const nearest = queue.slice(0, WORKING_SET).map((prompt) => prompt.item);
    expect(nearest.every((square) => rank1.includes(square))).toBe(true);
  });

  test("from Black's side the working set is the squares nearest Black", () => {
    const queue = buildQueue(newProgress(today), "fb", today, lcg(3));

    expect(queue.slice(0, WORKING_SET).every((p) => p.item.endsWith("8"))).toBe(
      true,
    );
  });

  test("every due square is asked in the first pass", () => {
    const due = ["a8", "b7", "c6", "d5", "e4"];
    const progress = withTable(
      newProgress(today),
      "fw",
      Object.fromEntries(
        due.map((square) => [square, item("known", 3, [today - 1], today)]),
      ),
    );

    const queue = buildQueue(progress, "fw", today, lcg(9));
    const firstPass = queue
      .slice(0, due.length + WORKING_SET)
      .map((p) => p.item);

    expect(due.every((square) => firstPass.includes(square))).toBe(true);
  });

  test("learning squares come before new ones in the working set", () => {
    const progress = withTable(newProgress(today), "fw", {
      h8: item("learning", 1, [today]),
      g8: item("learning", 1, [today]),
    });

    const firstPass = buildQueue(progress, "fw", today, lcg(2))
      .slice(0, WORKING_SET)
      .map((prompt) => prompt.item);

    expect(firstPass).toContain("h8");
    expect(firstPass).toContain("g8");
  });

  test("with fewer than 20 to practise it fills up with other squares", () => {
    const queue = buildQueue(half("fw"), "fw", today, lcg(4));

    expect(queue).toHaveLength(SESSION_SIZE);
  });

  test("does not change the progress it reads", () => {
    const progress = half("fb");
    const copy = structuredClone(progress);

    buildQueue(progress, "fb", today, lcg(5));

    expect(progress).toEqual(copy);
  });

  test("the same random numbers give the same queue", () => {
    const one = buildQueue(newProgress(today), "nw", today, lcg(8));
    const two = buildQueue(newProgress(today), "nw", today, lcg(8));

    expect(one).toEqual(two);
  });

  test("spreads out a queue whose shuffle put the same square side by side", () => {
    const queue = buildQueue(newProgress(today), "fw", today, sequence(0.5));

    expect(
      queue.filter(
        (prompt, at) => at > 0 && prompt.item === queue[at - 1]!.item,
      ),
    ).toEqual([]);
  });
});

describe("requeue", () => {
  const queue = Array.from({ length: SESSION_SIZE }, (_, at) => ({
    step: "fw" as const,
    item: SQUARES[at]!,
  }));
  const again = { step: "fw" as const, item: "z" };

  test("puts a missed prompt back three places on, and keeps the length", () => {
    const after = requeue(queue, 4, again);

    expect(after).toHaveLength(SESSION_SIZE);
    expect(after[7]).toBe(again);
    expect(after.slice(0, 7)).toEqual(queue.slice(0, 7));
    expect(after.slice(8)).toEqual(queue.slice(7, SESSION_SIZE - 1));
  });

  test("drops it when there is no room left in the session", () => {
    expect(requeue(queue, SESSION_SIZE - 3, again)).toEqual(queue);
  });

  test("does not change the queue it is given", () => {
    const copy = [...queue];

    requeue(queue, 0, again);

    expect(queue).toEqual(copy);
  });
});

describe("dayNumber", () => {
  test("is the local calendar day, whatever the time of day", () => {
    const morning = dayNumber(new Date(2026, 11, 13, 0, 5));
    const night = dayNumber(new Date(2026, 11, 13, 23, 55));
    const after = dayNumber(new Date(2026, 11, 14, 0, 5));

    expect(night).toBe(morning);
    expect(after).toBe(morning + 1);
  });
});
