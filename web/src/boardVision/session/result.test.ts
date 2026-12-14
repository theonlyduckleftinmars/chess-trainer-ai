import { describe, expect, test } from "vitest";
import {
  allMastered,
  item,
  progressWith,
  today,
} from "@/test/boardVisionProgress";
import type { Item, Prompt } from "../mastery";
import type { SquareSessionId } from "./queues";
import { buildResult, plural, titleOf } from "./result";

const find = (square: string): Prompt => ({ step: "fw", item: square });
const day = () => today();

function tally(
  session: SquareSessionId,
  over: Partial<Parameters<typeof buildResult>[0]> = {},
) {
  const start = progressWith({});
  return {
    session,
    early: false,
    right: 0,
    answered: 0,
    touched: [] as Prompt[],
    missed: [] as Prompt[],
    start,
    final: start,
    today: day(),
    ...over,
  };
}

const known: Item = { ...item("known", day() + 1) };

describe("titles", () => {
  test.each([
    ["fw", "Find the square, White's side"],
    ["nw", "Name the square, White's side"],
    ["fb", "Find the square, Black's side"],
    ["nb", "Name the square, Black's side"],
    ["check", "2-minute check"],
    ["mix", "Practice"],
  ] as [SquareSessionId, string][])("%s is called %s", (session, title) => {
    expect(titleOf(session)).toBe(title);
  });
});

test("plural uses the one form for exactly one", () => {
  expect(plural(1, "square", "squares")).toBe("1 square");
  expect(plural(0, "square", "squares")).toBe("0 squares");
  expect(plural(2, "square goes", "squares go")).toBe("2 squares go");
});

describe("what moved up", () => {
  test("lists each square under the state it reached, in the order it was first answered", () => {
    const start = progressWith({
      fw: {
        b3: item("known", day()),
        c4: item("learning", day()),
        g8: { state: "new", run: 0, days: [], due: 0 },
      },
    });
    const final = progressWith({
      fw: {
        b3: item("mastered", day() + 21),
        c4: item("known", day() + 1),
        g8: item("learning", day()),
        d6: item("known", day() + 1),
      },
    });

    const result = buildResult(
      tally("fw", {
        start,
        final,
        touched: ["c4", "b3", "g8", "d6"].map(find),
      }),
    );

    expect(result.up).toEqual({
      mastered: ["b3"],
      known: ["c4", "d6"],
      learning: ["g8"],
    });
  });

  test("a square that stayed where it was, or fell back, is not listed", () => {
    const start = progressWith({
      fw: { c4: item("known", day()), d4: item("mastered", day() + 5) },
    });
    const final = progressWith({
      fw: { c4: item("known", day()), d4: item("learning", day()) },
    });

    const result = buildResult(
      tally("fw", { start, final, touched: [find("c4"), find("d4")] }),
    );

    expect(result.up).toEqual({ mastered: [], known: [], learning: [] });
  });

  test("a square still new after the session is not listed", () => {
    const result = buildResult(tally("fw", { touched: [find("c4")] }));

    expect(result.up.learning).toEqual([]);
  });

  test("in a mixed session each square says which step it came from", () => {
    const start = progressWith({ fw: { c4: item("known", day()) } });
    const final = progressWith({
      fw: { c4: item("mastered", day() + 21) },
      nb: { c4: item("learning", day()) },
    });

    const result = buildResult(
      tally("check", {
        start,
        final,
        touched: [find("c4"), { step: "nb", item: "c4" }],
      }),
    );

    expect(result.up.mastered).toEqual(["c4 (Find, White's side)"]);
    expect(result.up.learning).toEqual(["c4 (Name, Black's side)"]);
  });
});

describe("needs review", () => {
  test("lists the missed squares in the order they were missed", () => {
    const result = buildResult(
      tally("fw", { missed: [find("d8"), find("b4")] }),
    );

    expect(result.review).toEqual(["d8", "b4"]);
  });

  test("in a mixed session each says which step to go back to", () => {
    const result = buildResult(
      tally("mix", { missed: [{ step: "fb", item: "d8" }] }),
    );

    expect(result.review).toEqual(["d8 (Find, Black's side)"]);
  });
});

describe("the next session", () => {
  test("counts the known squares and the missed ones due tomorrow, and explains the second day", () => {
    const final = progressWith({
      fw: { a1: known, a2: known, a3: item("learning", day()) },
    });

    const result = buildResult(
      tally("fw", {
        final,
        missed: [find("a3"), find("a2")],
      }),
    );

    expect(result.nextLine).toBe("Tomorrow, 3 squares due.");
    expect(result.why).toBe(
      "Mastery needs a second day. A square you got to known today can be mastered tomorrow at the earliest.",
    );
  });

  test("says one square, not 1 squares", () => {
    const final = progressWith({ fw: { a1: known } });

    expect(buildResult(tally("fw", { final })).nextLine).toBe(
      "Tomorrow, 1 square due.",
    );
  });

  test("with nothing due it still says so plainly", () => {
    expect(buildResult(tally("fw")).nextLine).toBe("Tomorrow, 0 squares due.");
  });

  test("a mastered step names the step that opens next", () => {
    const final = progressWith({ fw: allMastered("fw") });

    const result = buildResult(tally("fw", { final }));

    expect(result.nextLine).toBe(
      "Step mastered. Next: Name the square, White's side.",
    );
    expect(result.why).toBe("");
  });

  test("the last square step leads on to the openings", () => {
    const final = progressWith({ nb: allMastered("nb") });

    expect(buildResult(tally("nb", { final })).nextLine).toBe(
      "Step mastered. Next: Play the move, openings.",
    );
  });

  test.each(["check", "mix"] as const)(
    "after a %s with nothing missed, everything is still mastered",
    (session) => {
      const result = buildResult(tally(session));

      expect(result.nextLine).toBe(
        "Everything is still mastered. Next check in about 3 weeks.",
      );
      expect(result.why).toBe(
        "Forgotten squares go back into their step until they are mastered again.",
      );
    },
  );

  test("after a check with misses, the forgotten squares go back into practice", () => {
    const one = buildResult(
      tally("check", { missed: [{ step: "fw", item: "c4" }] }),
    );
    const two = buildResult(
      tally("check", {
        missed: [
          { step: "fw", item: "c4" },
          { step: "nw", item: "c4" },
        ],
      }),
    );

    expect(one.nextLine).toBe(
      "1 square goes back into practice, starting tomorrow.",
    );
    expect(two.nextLine).toBe(
      "2 squares go back into practice, starting tomorrow.",
    );
  });
});

test("the result carries the count, the title and whether it ended early", () => {
  const result = buildResult(
    tally("fb", { early: true, right: 3, answered: 5 }),
  );

  expect(result).toMatchObject({
    session: "fb",
    early: true,
    right: 3,
    answered: 5,
    title: "Find the square, Black's side",
  });
});
