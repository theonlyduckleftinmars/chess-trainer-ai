import { expect, test } from "vitest";
import {
  allMastered,
  item,
  progressWith,
  today,
} from "@/test/boardVisionProgress";
import type { KindId } from "../mastery";
import { buildPlayResult, type PlayTally } from "./playResult";

const start = progressWith({});

function tally(over: Partial<PlayTally> = {}): PlayTally {
  return {
    early: false,
    right: 18,
    answered: 20,
    touched: [],
    missed: [],
    start,
    final: start,
    today: today(),
    ...over,
  };
}

function finalWith(kinds: Partial<Record<KindId, ReturnType<typeof item>>>) {
  return progressWith({ play: kinds });
}

test("the result is named for the openings and carries the counts and the SANs you missed", () => {
  const result = buildPlayResult(
    tally({ missed: ["d4", "Nbd2"], early: true }),
  );

  expect(result).toMatchObject({
    session: "play",
    early: true,
    right: 18,
    answered: 20,
    title: "Play the move, openings",
    review: ["d4", "Nbd2"],
  });
});

test("what moved up is grouped by the state each kind reached, in words", () => {
  const result = buildPlayResult(
    tally({
      touched: ["capture", "piece", "pawn", "castle"],
      final: finalWith({
        capture: item("mastered", today() + 21),
        piece: item("mastered", today() + 21),
        pawn: item("known", today() + 1),
        castle: item("learning", today()),
      }),
    }),
  );

  expect(result.up).toEqual({
    mastered: ["Captures", "Piece moves"],
    known: ["Pawn moves"],
    learning: ["Castling"],
  });
});

test("a kind that did not change state, or that was already mastered, is not listed", () => {
  const known = finalWith({ pawn: item("known", today() + 1) });

  const result = buildPlayResult(
    tally({
      touched: ["pawn", "check"],
      start: known,
      final: finalWith({
        pawn: item("known", today() + 1),
        check: item("new"),
      }),
    }),
  );

  expect(result.up).toEqual({ mastered: [], known: [], learning: [] });
});

test("the next line counts the kinds that are due tomorrow, with the ones you missed, and says why mastery takes a second day", () => {
  const result = buildPlayResult(
    tally({
      missed: ["d4", "Nf3", "e5"],
      touched: ["pawn", "piece", "capture"],
      final: finalWith({
        capture: item("known", today() + 1),
        pawn: item("learning", today()),
        piece: item("learning", today()),
      }),
    }),
  );

  expect(result.nextLine).toBe("Tomorrow, 3 kinds due.");
  expect(result.why).toBe(
    "Mastery needs a second day. A kind of move you got to known today can be mastered tomorrow at the earliest.",
  );
});

test("one kind due reads in the singular", () => {
  const result = buildPlayResult(
    tally({ final: finalWith({ check: item("known", today() + 1) }) }),
  );

  expect(result.nextLine).toBe("Tomorrow, 1 kind due.");
});

test("when the last kind is mastered the whole of Board vision is", () => {
  const result = buildPlayResult(
    tally({ final: progressWith({ play: allMastered("play") }) }),
  );

  expect(result.nextLine).toBe("Board vision mastered.");
  expect(result.why).toBe("");
});
