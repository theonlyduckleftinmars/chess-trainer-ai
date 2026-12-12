import { expect, test } from "vitest";
import { mistakeTypes } from "@/lib/vocab";
import {
  aChecked,
  aPuzzle,
  anAnswer,
  notChecked,
  revealed,
  wrongGuess,
} from "@/test/puzzlesServer";
import { checkedSchema, puzzleSchema } from "@/lib/puzzles";
import {
  answerLabel,
  boardLabel,
  chancesText,
  contextText,
  hintText,
  resultOf,
  strikeFor,
} from "./words";

const puzzle = puzzleSchema.parse(aPuzzle());
const result = (value: unknown) => resultOf(checkedSchema.parse(value));

test.each(mistakeTypes)(
  "the first hint for %s says what went wrong in the game",
  (type) => {
    const text = hintText({ ...puzzle, type }, 1);
    expect(text).toMatch(/^In the game (you|your move) /);
    expect(text).not.toMatch(/\b[a-h][1-8]\b/);
  },
);

test("the second hint names the piece and its square in words", () => {
  expect(hintText(puzzle, 2)).toBe("Move your pawn on d2.");
  expect(
    hintText({ ...puzzle, hint_piece: "knight", hint_square: "g1" }, 2),
  ).toBe("Move your knight on g1.");
});

test("the board label and the context hold neither the game's move nor the better move", () => {
  const answer = anAnswer();
  const shown = [boardLabel(puzzle), contextText(puzzle)].join(" ");

  expect(shown).toContain("White to move after Bc5.");
  expect(shown).toContain("Your opponent just played Bc5.");
  for (const hidden of [
    answer.game_san,
    answer.best_san,
    answer.game_move,
    answer.best_move,
  ]) {
    expect(shown).not.toContain(hidden);
  }
});

test("the context says who plays which side, where, and what just happened", () => {
  expect(contextText(puzzle)).toBe(
    "From your blitz game on Lichess, Dec 3. You play White. Your opponent just played Bc5. Find a better move than the one you played.",
  );
  expect(
    contextText({ ...puzzle, previous_san: null, previous_move: null }),
  ).toContain("You move first.");
});

test("the label after the end names both moves", () => {
  expect(answerLabel(anAnswer())).toBe(
    "The position before your move. The better move was d3. In the game you played Nxe5.",
  );
});

test("the result lines give two chances and name no severity", () => {
  const lines = [
    aChecked(),
    wrongGuess,
    { ...wrongGuess, result: "game_move" },
  ].map((value) => result(value).text);

  expect(lines).toEqual([
    "Solved. Your winning chance stays at 62%.",
    "Not quite. Your winning chance goes from 62% to 40%. Your opponent's best reply would be Qxe5+.",
    "That's the move you played in the game. Your winning chance goes from 62% to 40%. Your opponent's best reply would be Qxe5+.",
  ]);
  for (const line of lines) {
    expect(line).not.toMatch(/inaccuracy|mistake|blunder/i);
  }
});

test("the chances read as one number when they round to the same", () => {
  expect(chancesText(62.4, 61.6)).toBe("Your winning chance stays at 62%.");
  expect(chancesText(62, 55)).toBe("Your winning chance goes from 62% to 55%.");
});

test.each([
  ["busy", "because another check was running"],
  ["engine_failed", "because the engine stopped"],
  ["something_new", "We couldn't check that move."],
])(
  "a move that could not be checked (%s) says so and says it was not counted",
  (reason, words) => {
    const line = result(notChecked(reason));

    expect(line.tone).toBe("unchecked");
    expect(line.text).toContain(words);
    expect(line.text).toContain("It wasn't counted as wrong.");
  },
);

test.each(["constructor", "__proto__", "toString", "hasOwnProperty"])(
  "a reason that is a name on every object (%s) gets the general sentence",
  (reason) => {
    expect(result(notChecked(reason)).text).toBe(
      "We couldn't check that move. It wasn't counted as wrong. Try it again.",
    );
  },
);

test("a reveal says here is the answer", () => {
  expect(result(revealed).text).toBe("Here is the answer.");
});

test("only a solved puzzle has a strike, and no other result has words", () => {
  const results = [
    "solved",
    "game_move",
    "not_good",
    "revealed",
    "not_checked",
  ] as const;

  expect(results.filter((value) => strikeFor(value, 0))).toEqual(["solved"]);
  expect(results.filter((value) => strikeFor(value, 2))).toEqual(["solved"]);
});

test("a solve says SOLVED, and FOUND IT when a hint was used", () => {
  expect(strikeFor("solved", 0)).toEqual({
    band: "SOLVED!",
    sticker: "SOLVED",
  });
  expect(strikeFor("solved", 1)).toEqual({
    band: "FOUND IT!",
    sticker: "FOUND IT",
  });
  expect(strikeFor("solved", 2)?.band).toBe("FOUND IT!");
});
