import { expect, test } from "vitest";
import {
  allMastered,
  item,
  progressWith,
  today,
} from "@/test/boardVisionProgress";
import { kindOf, newProgress } from "../mastery";
import { LINES } from "./lines";
import { isYourPly, pickLine, sideOfLine } from "./pickLine";

function seeded(seed: number) {
  let state = seed;
  return () => (state = (state * 16807) % 2147483647) / 2147483647;
}

const fresh = newProgress(0);

test("the first line is White's and the sides alternate after it", () => {
  expect([1, 2, 3, 4].map(sideOfLine)).toEqual([
    "white",
    "black",
    "white",
    "black",
  ]);
});

test("White plays the even plies and Black the odd ones", () => {
  expect([0, 1, 2, 3].map((ply) => isYourPly(ply, "white"))).toEqual([
    true,
    false,
    true,
    false,
  ]);
  expect([0, 1, 2, 3].map((ply) => isYourPly(ply, "black"))).toEqual([
    false,
    true,
    false,
    true,
  ]);
});

test("a line that was already used this session is not picked again", () => {
  const used = LINES.slice(0, 3);

  for (let n = 1; n <= 50; n += 1) {
    const line = pickLine(fresh, 0, "white", used, seeded(n));
    expect(used).not.toContain(line);
  }
});

test("when every line has been used, any line may come back", () => {
  expect(LINES).toContain(pickLine(fresh, 0, "white", LINES, () => 0));
});

test("the lowest roll gives the first unused line and the highest gives the last", () => {
  expect(pickLine(fresh, 0, "white", [], () => 0)).toBe(LINES[0]);
  expect(pickLine(fresh, 0, "white", [], () => 0.999999)).toBe(LINES.at(-1));
});

function castlingShare(progress: ReturnType<typeof progressWith>) {
  const random = seeded(7);
  const draws = 3000;
  let castling = 0;
  for (let n = 0; n < draws; n += 1) {
    const line = pickLine(progress, today(), "white", [], random);
    const yours = line.moves.filter((_, ply) => isYourPly(ply, "white"));
    if (yours.some(({ san }) => kindOf(san) === "castle")) castling += 1;
  }
  return castling / draws;
}

test("lines whose moves are in a kind you still have to master come up more often", () => {
  const masteredExceptCastling = progressWith({
    play: { ...allMastered("play"), castle: item("learning", today()) },
  });
  const allDone = progressWith({ play: allMastered("play") });

  expect(castlingShare(masteredExceptCastling)).toBeGreaterThan(
    castlingShare(allDone) * 1.4,
  );
});

test("a mastered kind that is due for review counts as one to practise", () => {
  const due = progressWith({
    play: { ...allMastered("play"), castle: item("mastered", today() - 1) },
  });
  const allDone = progressWith({ play: allMastered("play") });

  expect(castlingShare(due)).toBeGreaterThan(castlingShare(allDone) * 1.4);
});
