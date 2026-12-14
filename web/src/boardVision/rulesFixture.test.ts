import { readFile } from "node:fs/promises";
import { expect, test } from "vitest";
import { z } from "zod";
import { newItem, next, type Item } from "./mastery";

const FIXTURE = "../backend/tests/fixtures/board_vision_rules.json";
const MIN_CASES = 15;

const fixture = z
  .object({
    cases: z.array(
      z.object({
        name: z.string(),
        answers: z.array(
          z.object({ day: z.number(), right: z.boolean(), ms: z.number() }),
        ),
        after: z.array(
          z.object({
            state: z.enum(["learning", "known", "mastered"]),
            run: z.number(),
            run_days: z.number(),
            last_day: z.number().nullable(),
            due_on: z.number(),
          }),
        ),
      }),
    ),
  })
  .parse(JSON.parse(await readFile(FIXTURE, "utf8")));

function asItem(row: (typeof fixture.cases)[number]["after"][number]): Item {
  return {
    state: row.state,
    run: row.run,
    runDays: row.run_days,
    lastDay: row.last_day,
    due: row.due_on,
  };
}

test("the shared file still holds the sequences the server is tested with", () => {
  expect(fixture.cases.length).toBeGreaterThanOrEqual(MIN_CASES);
  for (const { answers, after } of fixture.cases) {
    expect(after).toHaveLength(answers.length);
  }
});

test.each(fixture.cases)(
  "the client rules give the server's state after every answer: $name",
  ({ answers, after }) => {
    let item: Item = newItem;
    answers.forEach((answer, at) => {
      item = next(item, answer.right, answer.ms, answer.day);

      expect(item).toEqual(asItem(after[at]!));
    });
  },
);
