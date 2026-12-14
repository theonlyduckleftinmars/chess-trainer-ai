import { expect, test } from "vitest";
import {
  aChecked,
  anAnswer,
  notChecked,
  revealed,
  wrongGuess,
} from "@/test/puzzlesServer";
import { checkedSchema, MAX_WRONG_TRIES } from "@/lib/puzzles";
import { reduce, START, type Event, type Session } from "./session";

const parsed = (value: unknown) => checkedSchema.parse(value);
const run = (events: Event[], from: Session = START) =>
  events.reduce(reduce, from);
const checked = (value: unknown, move?: string): Event => ({
  type: "checked",
  checked: parsed(value),
  move,
});

test("a puzzle starts with no hints, no wrong tries and no end", () => {
  expect(START).toEqual({
    hints: 0,
    wrongTries: 0,
    tries: 0,
    last: null,
    tried: null,
    ended: null,
  });
});

test("hints come one at a time and stop at two", () => {
  const hints = [1, 2, 3, 4].map(
    (count) => run(Array(count).fill({ type: "hint" })).hints,
  );
  expect(hints).toEqual([1, 2, 2, 2]);
});

test("a wrong move and the game's move each count one wrong try, and the try goes on", () => {
  const after = run([
    checked(wrongGuess),
    checked({ ...wrongGuess, result: "game_move" }),
  ]);
  expect(after.wrongTries).toBe(2);
  expect(after.tries).toBe(2);
  expect(after.ended).toBeNull();
});

test.each(["busy", "engine_failed", "no_engine", "something_new"])(
  "a move that could not be checked (%s) is never a wrong try and never ends the try",
  (reason) => {
    const after = run([checked(wrongGuess), checked(notChecked(reason))]);
    expect(after.wrongTries).toBe(1);
    expect(after.ended).toBeNull();
    expect(after.last?.result).toBe("not_checked");
  },
);

test("wrong tries stop at the most the API takes", () => {
  const after = run(
    Array.from({ length: MAX_WRONG_TRIES + 5 }, () => checked(wrongGuess)),
  );
  expect(after.wrongTries).toBe(MAX_WRONG_TRIES);
});

test("a solve and a reveal end the try with the answer", () => {
  expect(run([checked(aChecked())]).ended).toEqual(anAnswer());
  expect(run([checked(revealed)]).ended).toEqual(anAnswer());
});

test("once the try has ended nothing changes it", () => {
  const ended = run([checked(aChecked())]);
  expect(run([{ type: "hint" }, checked(wrongGuess)], ended)).toBe(ended);
});

test("the move that was tried is kept with its answer", () => {
  const after = run([
    checked(wrongGuess, "f3e5"),
    checked(notChecked("busy"), "d2d3"),
  ]);
  expect(after.tried).toBe("d2d3");
  expect(run([checked(wrongGuess)]).tried).toBeNull();
});

test("each answer is a new line, so the status region says it again", () => {
  const first = run([checked(wrongGuess)]);
  const second = run([checked(wrongGuess)], first);
  expect(second.tries).toBe(first.tries + 1);
});
