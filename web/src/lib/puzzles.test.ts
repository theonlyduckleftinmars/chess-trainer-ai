import { expect, test } from "vitest";
import {
  aBatch,
  aChecked,
  aPuzzle,
  anAnswer,
  notChecked,
  revealed,
  wrongGuess,
} from "@/test/puzzlesServer";
import {
  checkedSchema,
  isFen,
  puzzleFilterSchema,
  puzzlesSchema,
} from "./puzzles";

const parses = (value: unknown) => puzzlesSchema.safeParse(value).success;
const checks = (value: unknown) => checkedSchema.safeParse(value).success;
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const MATED = "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1";

test("the batch the API gives parses, and so does an empty one", () => {
  expect(parses(aBatch())).toBe(true);
  expect(
    parses({ puzzles: [], due: 0, new: 0, next_due_at: null, games: 0 }),
  ).toBe(true);
});

test("a first move has no previous move", () => {
  expect(
    parses(
      aBatch([
        aPuzzle({ fen: START, previous_move: null, previous_san: null }),
      ]),
    ),
  ).toBe(true);
});

test.each([
  ["text that is not a position", "not a fen"],
  ["a board with no kings", "8/8/8/8/8/8/8/8 w - - 0 1"],
  [
    "a position with a missing rank",
    "rnbqkbnr/pppppppp/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
  ],
  ["a position where the side to move has no move", MATED],
  ["an empty position", ""],
])(
  "a FEN that is %s is a bad answer, so it never reaches the board",
  (_, fen) => {
    expect(isFen(fen)).toBe(false);
    expect(parses(aBatch([aPuzzle({ fen })]))).toBe(false);
  },
);

test.each([
  ["a hint square off the board", { hint_square: "i9" }],
  ["a hint piece that is not a piece", { hint_piece: "dragon" }],
  ["a previous move that is not a move", { previous_move: "e2-e4" }],
  ["an unknown severity", { severity: "terrible" }],
  ["an unknown type", { type: "blundered_badly" }],
  ["a half-move of 0", { half_move: 0 }],
  ["a half-move past the longest game", { half_move: 601 }],
  ["a game id that is not an id", { game_id: "game-1" }],
  ["a repeat that is not true or false", { repeat: "yes" }],
])("%s is a bad answer", (_, change) => {
  expect(parses(aBatch([aPuzzle(change)]))).toBe(false);
});

test("more than ten puzzles, or a negative count, is a bad answer", () => {
  expect(parses(aBatch(Array.from({ length: 11 }, () => aPuzzle())))).toBe(
    false,
  );
  expect(parses(aBatch([aPuzzle()], { due: -1 }))).toBe(false);
  expect(parses(aBatch([aPuzzle()], { next_due_at: "tomorrow" }))).toBe(false);
});

test("each kind of attempt answer parses", () => {
  for (const answer of [aChecked(), wrongGuess, notChecked("busy"), revealed]) {
    expect(checks(answer)).toBe(true);
  }
});

test("an attempt that ends without the answer, or that goes on with one, is a bad answer", () => {
  expect(checks(aChecked({ answer: null }))).toBe(false);
  expect(checks({ ...revealed, answer: null })).toBe(false);
  expect(checks({ ...wrongGuess, answer: anAnswer() })).toBe(false);
  expect(checks({ ...notChecked("busy"), answer: anAnswer() })).toBe(false);
});

test("an answer whose best move is not a move is a bad answer", () => {
  expect(checks(aChecked({ answer: anAnswer({ best_move: "d3" }) }))).toBe(
    false,
  );
  expect(checks(aChecked({ result: "won" }))).toBe(false);
});

test("a reason the page does not know still parses, so it can say it could not check", () => {
  expect(checks(notChecked("something_new"))).toBe(true);
});

test("the filter keeps a known type and phase and drops anything else", () => {
  expect(
    puzzleFilterSchema.parse({ type: "left_piece", phase: "endgame" }),
  ).toEqual({
    type: "left_piece",
    phase: "endgame",
  });
  expect(puzzleFilterSchema.parse({ type: "nonsense", phase: 4 })).toEqual({});
});
