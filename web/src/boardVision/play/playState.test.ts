import { expect, test } from "vitest";
import { newProgress, SESSION_SIZE } from "../mastery";
import { INTRO } from "../session/feedback";
import { LINES } from "./lines";
import { pickLine, sideOfLine } from "./pickLine";
import { playMissed, playRight } from "./playFeedback";
import {
  opening,
  playReducer,
  shownCount,
  startPlay,
  type PlayAction,
  type PlayState,
} from "./playState";

const progress = newProgress(0);
const italian = LINES[0]!;
const twoKnights = LINES[1]!;

const right = (): PlayAction => ({
  type: "right",
  kind: "pawn",
  progress,
  feedback: playRight(500, "new", "learning", "pawn"),
});

const missed = (): PlayAction => ({
  type: "missed",
  kind: "pawn",
  tried: { from: "e2", to: "e3" },
  progress,
  feedback: playMissed("e4"),
});

function run(state: PlayState, ...actions: PlayAction[]) {
  return actions.reduce(playReducer, state);
}

test("as White the session opens on your first move, and says so", () => {
  const state = startPlay(italian, progress);

  expect(state).toMatchObject({
    side: "white",
    ply: 0,
    asked: 0,
    phase: "user",
    answered: 0,
    feedback: INTRO,
    say: "Italian Game, as White. Play e4.",
  });
  expect(shownCount(state)).toBe(0);
});

test("as Black the opponent moves first and nothing is asked until they have", () => {
  const state = { ...startPlay(italian, progress), ...opening(italian, 2) };

  expect(state).toMatchObject({
    side: "black",
    asked: null,
    phase: "reply",
    say: "Italian Game, as Black. White moves first.",
  });

  const replied = playReducer(state, { type: "tick" });

  expect(replied).toMatchObject({
    ply: 1,
    asked: 1,
    phase: "user",
    say: "White plays e4. Play e5.",
  });
});

test("a right move is played at once, counted, and the opponent replies next", () => {
  const state = startPlay(italian, progress);

  const after = playReducer(state, right());

  expect(after).toMatchObject({
    ply: 1,
    answered: 1,
    right: 1,
    phase: "reply",
    touched: ["pawn"],
    selected: null,
  });
  expect(shownCount(after)).toBe(1);
  expect(after.say).toBe("Right.");
});

test("the reply is announced with the feedback it follows, then the next prompt is asked", () => {
  const state = startPlay(italian, progress);

  const after = run(state, right(), { type: "tick" });

  expect(after).toMatchObject({ ply: 2, asked: 2, phase: "user" });
  expect(after.say).toBe("Right. Black plays e5. Play Nf3.");
});

test("a wrong move holds the position, counts as answered, and is remembered by its SAN", () => {
  const state = startPlay(italian, progress);

  const after = playReducer(state, missed());

  expect(after).toMatchObject({
    ply: 0,
    phase: "miss",
    answered: 1,
    right: 0,
    attempt: { from: "e2", to: "e3" },
    missed: ["e4"],
  });
  expect(shownCount(after)).toBe(0);
});

test("after the reveal the right move is played and the opponent replies", () => {
  const state = startPlay(italian, progress);

  const after = run(state, missed(), { type: "tick" });

  expect(after).toMatchObject({
    ply: 1,
    attempt: null,
    phase: "reply",
    answered: 1,
  });
  expect(shownCount(after)).toBe(1);
});

test("missing the same move twice lists it once", () => {
  const once = playReducer(startPlay(italian, progress), missed());

  const again = playReducer(
    { ...once, phase: "user", attempt: null },
    missed(),
  );

  expect(again.missed).toEqual(["e4"]);
});

test("picking a piece selects it and picking it again lets go", () => {
  const state = startPlay(italian, progress);

  const picked = playReducer(state, { type: "select", square: "e2" });

  expect(picked.selected).toBe("e2");
  expect(
    playReducer(picked, { type: "select", square: "e2" }).selected,
  ).toBeNull();
  expect(playReducer(picked, { type: "select", square: "d2" }).selected).toBe(
    "d2",
  );
});

test("nothing is taken while the opponent is moving or a miss is on show", () => {
  const state = startPlay(italian, progress);
  const replying = playReducer(state, right());
  const showing = playReducer(state, missed());

  for (const waiting of [replying, showing]) {
    expect(playReducer(waiting, { type: "select", square: "d2" })).toBe(
      waiting,
    );
    expect(playReducer(waiting, right())).toBe(waiting);
    expect(playReducer(waiting, missed())).toBe(waiting);
  }
});

test("a line that ends on the opponent's reply waits, then the next line starts from the other side", () => {
  let state = startPlay(italian, progress);
  while (state.phase !== "next") {
    state =
      state.phase === "user"
        ? playReducer(state, right())
        : playReducer(state, { type: "tick" });
  }

  expect(state.ply).toBe(italian.moves.length);
  expect(playReducer(state, { type: "tick" })).toBe(state);

  const next = playReducer(state, { type: "line", line: twoKnights });

  expect(next).toMatchObject({
    line: twoKnights,
    lineNo: 2,
    side: "black",
    ply: 0,
    phase: "reply",
    used: [italian, twoKnights],
  });
  expect(next.answered).toBe(state.answered);
});

test("a line is only started when the last one is over", () => {
  const state = startPlay(italian, progress);

  expect(playReducer(state, { type: "line", line: twoKnights })).toBe(state);
});

test("a whole session is 20 of your moves, across lines that alternate sides, then it closes", () => {
  let state = startPlay(italian, progress);
  const sides = [state.side];
  let guard = 0;
  while (state.phase !== "closing" && guard++ < 500) {
    if (state.phase === "user") state = playReducer(state, right());
    else if (state.phase === "next") {
      const line = pickLine(
        progress,
        0,
        sideOfLine(state.lineNo + 1),
        state.used,
        () => 0,
      );
      state = playReducer(state, { type: "line", line });
      sides.push(state.side);
    } else state = playReducer(state, { type: "tick" });
  }

  expect(state.phase).toBe("closing");
  expect(state.answered).toBe(SESSION_SIZE);
  expect(state.right).toBe(SESSION_SIZE);
  expect(shownCount(state)).toBe(SESSION_SIZE);
  expect(sides.length).toBeGreaterThanOrEqual(3);
  sides.forEach((side, at) => {
    expect(side).toBe(at % 2 === 0 ? "white" : "black");
  });
  expect(new Set(state.used).size).toBe(state.used.length);
});

test("the 20th move closes the session even when it was a miss, once the right move has been shown", () => {
  let state = { ...startPlay(italian, progress), answered: SESSION_SIZE - 1 };

  state = playReducer(state, missed());

  expect(state.phase).toBe("miss");
  expect(shownCount(state)).toBe(SESSION_SIZE - 1);
  expect(playReducer(state, { type: "tick" }).phase).toBe("closing");
});
