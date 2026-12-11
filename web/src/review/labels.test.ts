import { describe, expect, test } from "vitest";
import type { FlaggedMove } from "@/lib/endpoints";
import {
  chancesText,
  graphLabel,
  mistakeTitle,
  moveNumber,
  positionLabel,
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

describe("the mistake panel", () => {
  test("numbers a move by the full move it belongs to", () => {
    expect([1, 2, 3, 4, 27, 28].map(moveNumber)).toEqual([1, 1, 2, 2, 14, 14]);
  });

  test("names the move the player made", () => {
    expect(mistakeTitle(aMistake(3), game)).toBe("Move 2: you played Nf3");
    expect(mistakeTitle(aMistake(4), game)).toBe("Move 2: you played Nc6");
  });

  test("gives the winning chances rounded to whole percents", () => {
    expect(
      chancesText(aMistake(3, { chance_before: 60.5, chance_after: 33.4 })),
    ).toBe("Winning chances: 61% to 33%");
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
