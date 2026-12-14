import { describe, expect, test } from "vitest";
import type { FlaggedMove } from "@/lib/endpoints";
import {
  chanceSwing,
  chartMove,
  flaggedMoveName,
  graphLabel,
  moveName,
  moveNumber,
  positionLabel,
  shortCaption,
  splitExplanation,
  tipText,
  unplayedMessage,
} from "./labels";
import { replay } from "./position";

function aMistake(
  halfMove: number,
  overrides: Partial<FlaggedMove> = {},
): FlaggedMove {
  return {
    half_move: halfMove,
    move: "a2a3",
    best_move: "e2e4",
    severity: "mistake",
    chance_before: 60,
    chance_after: 40,
    explanation: "text",
    llm_explanation: null,
    human_moves: null,
    ...overrides,
  };
}

const game = replay("e2e4 e7e5 g1f3 b8c6".split(" "));

describe("what the board says about the position", () => {
  test("names the starting position", () => {
    expect(positionLabel(game, [], 0, "white")).toBe("Starting position.");
  });

  test.each([
    [1, "white", "After move 1: you played e4."],
    [2, "white", "After move 1: your opponent played e5."],
    [3, "white", "After move 2: you played Nf3."],
    [1, "black", "After move 1: your opponent played e4."],
    [4, "black", "After move 2: you played Nc6."],
  ] as const)(
    "after half-move %i for a %s player it says %s",
    (position, color, text) => {
      expect(positionLabel(game, [], position, color)).toBe(text);
    },
  );

  test.each([
    ["inaccuracy", "an inaccuracy"],
    ["mistake", "a mistake"],
    ["blunder", "a blunder"],
  ] as const)(
    "says the next move was %s when a mistake starts here",
    (severity, article) => {
      expect(positionLabel(game, [aMistake(3, { severity })], 2, "white")).toBe(
        `After move 1: your opponent played e5. Your next move, Nf3, was ${article}.`,
      );
    },
  );

  test("says it at the starting position for a mistake on the first move", () => {
    expect(positionLabel(game, [aMistake(1)], 0, "white")).toBe(
      "Starting position. Your next move, e4, was a mistake.",
    );
  });

  test("says nothing about a mistake once it has been played", () => {
    expect(positionLabel(game, [aMistake(3)], 3, "white")).toBe(
      "After move 2: you played Nf3.",
    );
  });
});

describe("the flagged moves", () => {
  test("numbers a move by the full move it belongs to", () => {
    expect([1, 2, 3, 4, 27, 28].map(moveNumber)).toEqual([1, 1, 2, 2, 14, 14]);
  });

  test("names a move the way a scoresheet does, with dots after a black move's number", () => {
    expect(moveName(3, "Nf3")).toBe("2. Nf3");
    expect(moveName(4, "Nc6")).toBe("2... Nc6");
    expect(flaggedMoveName(aMistake(3), game)).toBe("2. Nf3");
    expect(flaggedMoveName(aMistake(4), game)).toBe("2... Nc6");
  });

  test("gives the winning chances before and after, rounded to whole percents", () => {
    expect(
      chanceSwing(aMistake(3, { chance_before: 60.5, chance_after: 33.4 })),
    ).toBe("61% \u2192 33%");
  });

  test("words the tooltip of a flagged move with its severity and the swing", () => {
    expect(
      tipText(
        aMistake(3, {
          severity: "blunder",
          chance_before: 54.2,
          chance_after: 23.1,
        }),
      ),
    ).toBe("Blunder: 54% \u2192 23%");
  });

  test("splits the better move off the end of a template explanation", () => {
    expect(
      splitExplanation(
        "This move made your position worse. Your opponent's best reply is Nxd5. Better was d4.",
      ),
    ).toEqual({
      lead: "This move made your position worse. Your opponent's best reply is Nxd5.",
      better: "d4",
    });
    expect(splitExplanation("Better was Nxf3+.")).toEqual({
      lead: "",
      better: "Nxf3+",
    });
  });

  test.each([
    "This move leaves your knight on c6 to be taken by a pawn.",
    "Better was Nxf3 for you.",
    "Better was d4. And then more.",
  ])(
    "leaves an explanation that does not end on the better move whole: %s",
    (text) => {
      expect(splitExplanation(text)).toEqual({ lead: text, better: null });
    },
  );
});

describe("the captions", () => {
  test("names the starting position", () => {
    expect(shortCaption(game, [], 0)).toBe("The starting position");
  });

  test("names the move just played, with its severity when it was flagged", () => {
    expect(shortCaption(game, [], 3)).toBe("After 2. Nf3");
    expect(shortCaption(game, [], 4)).toBe("After 2... Nc6");
    expect(shortCaption(game, [aMistake(3, { severity: "blunder" })], 3)).toBe(
      "After 2. Nf3, a blunder",
    );
    expect(
      shortCaption(game, [aMistake(3, { severity: "inaccuracy" })], 3),
    ).toBe("After 2. Nf3, an inaccuracy");
  });

  test("labels the chart by the move to be played from a position, and by the last move at the end", () => {
    expect(
      [0, 1, 2, 20, 21].map((position) => chartMove(position, 69)),
    ).toEqual([1, 1, 2, 11, 11]);
    expect(chartMove(69, 69)).toBe(35);
    expect(chartMove(70, 70)).toBe(35);
  });
});

describe("the graph's label", () => {
  const chances = [50, 55.4, 61.2, 40.1];

  test("says where the chances start and end and lists every mistake", () => {
    expect(
      graphLabel(chances, [
        aMistake(3, { severity: "inaccuracy" }),
        aMistake(5, { severity: "mistake" }),
        aMistake(7, { severity: "blunder" }),
      ]),
    ).toBe(
      "Your winning chances, from 50% at the start to 40% at the end. Inaccuracy at move 2, mistake at move 3, and blunder at move 4.",
    );
  });

  test("lists one mistake and two mistakes", () => {
    expect(graphLabel(chances, [aMistake(3, { severity: "blunder" })])).toBe(
      "Your winning chances, from 50% at the start to 40% at the end. Blunder at move 2.",
    );
    expect(
      graphLabel(chances, [
        aMistake(3, { severity: "blunder" }),
        aMistake(5, { severity: "blunder" }),
      ]),
    ).toContain("Blunder at move 2 and blunder at move 3.");
  });

  test("says there were no mistakes", () => {
    expect(graphLabel(chances, [])).toBe(
      "Your winning chances, from 50% at the start to 40% at the end. No mistakes.",
    );
  });
});

describe("a move list that could not all be played", () => {
  test("says nothing when every move was played", () => {
    expect(unplayedMessage(game)).toBeNull();
  });

  test("says where the readable part ends", () => {
    expect(unplayedMessage(replay(["e2e4", "e7e5", "e1e3"]))).toBe(
      "We couldn't read this game's moves after move 1. Showing the game up to there.",
    );
  });

  test("says so when not even the first move could be read", () => {
    expect(unplayedMessage(replay(["nonsense"]))).toBe(
      "We couldn't read this game's moves.",
    );
  });
});
