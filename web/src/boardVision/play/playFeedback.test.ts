import { expect, test } from "vitest";
import { plain } from "../session/feedback";
import { playMissed, playRight } from "./playFeedback";

test("a quick right move that stays where it was just says Right.", () => {
  expect(plain(playRight(900, "learning", "learning", "pawn"))).toBe("Right.");
});

test("moving a kind up to known names the kind in bold, not in mono", () => {
  const feedback = playRight(900, "learning", "known", "capture");

  expect(plain(feedback)).toBe("Right. Captures moved up to known.");
  expect(feedback.ok).toBe(true);
  expect(feedback.parts).toEqual([
    "Right. ",
    { strong: "Captures" },
    " moved up to known.",
  ]);
});

test("mastering a kind says so", () => {
  expect(plain(playRight(900, "known", "mastered", "castle"))).toBe(
    "Right. Castling mastered.",
  );
  expect(plain(playRight(900, "new", "mastered", "check"))).toBe(
    "Right. Checks mastered.",
  );
  expect(plain(playRight(900, "learning", "known", "piece"))).toBe(
    "Right. Piece moves moved up to known.",
  );
});

test("a slow right move shows the time and says quick answers count, whatever it would have moved up", () => {
  expect(plain(playRight(4200, "known", "mastered", "pawn"))).toBe(
    "Right, 4.2 s. Quick answers count toward mastery.",
  );
});

test("a wrong move says so, points at the blue arrow and names the right move in mono", () => {
  const feedback = playMissed("Nc3");

  expect(feedback.ok).toBe(false);
  expect(feedback.parts).toEqual([
    { strong: "Not that one." },
    " The blue arrow shows ",
    { square: "Nc3" },
    ".",
  ]);
  expect(plain(feedback)).toBe("Not that one. The blue arrow shows Nc3.");
});
