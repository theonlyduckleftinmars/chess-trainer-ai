import { expect, test } from "vitest";
import { CHECK_EVERY_DAYS, itemsOf, newProgress, STEP_IDS } from "./mastery";
import { answersBody, dayIso, isoDay, progressFromSaved } from "./saved";

test("an ISO date and a day number turn into each other, whatever the time zone", () => {
  expect(dayIso(isoDay("2026-12-14"))).toBe("2026-12-14");
  expect(isoDay("2026-12-15") - isoDay("2026-12-14")).toBe(1);
  expect(isoDay("2027-01-01") - isoDay("2026-12-31")).toBe(1);
  expect(dayIso(0)).toBe("1970-01-01");
});

test("nothing saved gives a new progress, with the check a full interval away", () => {
  const progress = progressFromSaved({ items: [], next_check_at: null }, 100);

  expect(progress).toEqual(newProgress(100));
  expect(progress.checkAt).toBe(100 + CHECK_EVERY_DAYS);
});

test("rows land in the step for their skill and side, and rows for nothing we have are left out", () => {
  const progress = progressFromSaved(
    {
      items: [
        {
          skill: "name",
          side: "black",
          item: "d5",
          state: "mastered",
          run: 3,
          run_days: 3,
          last_day: "2026-12-10",
          due_on: "2027-01-01",
        },
        {
          skill: "move",
          side: "black",
          item: "pawn",
          state: "known",
          run: 3,
          run_days: 1,
          last_day: "2026-12-10",
          due_on: "2026-12-11",
        },
        {
          skill: "move",
          side: "white",
          item: "d5",
          state: "known",
          run: 3,
          run_days: 1,
          last_day: "2026-12-10",
          due_on: "2026-12-11",
        },
      ],
      next_check_at: null,
    },
    0,
  );

  expect(progress.steps.nb.d5).toMatchObject({ state: "mastered", runDays: 3 });
  expect(progress.steps.nw.d5!.state).toBe("new");
  expect(progress.steps.play.pawn!.state).toBe("new");
  for (const id of STEP_IDS) {
    expect(Object.keys(progress.steps[id])).toEqual([...itemsOf(id)]);
  }
});

test("a body names each answer by skill, side and item, and carries one local day", () => {
  expect(
    answersBody(
      [
        { step: "fw", item: "e4", ok: true, ms: 900 },
        { step: "nb", item: "a8", ok: false, ms: 3500 },
        { step: "play", item: "castle", ok: true, ms: 1200 },
      ],
      isoDay("2026-12-14"),
    ),
  ).toEqual({
    answers: [
      { skill: "find", side: "white", item: "e4", right: true, ms: 900 },
      { skill: "name", side: "black", item: "a8", right: false, ms: 3500 },
      { skill: "move", side: "white", item: "castle", right: true, ms: 1200 },
    ],
    played_on: "2026-12-14",
  });
});
