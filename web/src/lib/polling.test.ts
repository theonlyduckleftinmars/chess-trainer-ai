import { expect, test } from "vitest";
import { POLL_MS, listPollMs } from "./polling";

const MINUTE_MS = 60_000;
const ONE_PAGE_PER_MINUTE = MINUTE_MS / POLL_MS;

test("a list of one page is polled every 3 seconds", () => {
  expect(listPollMs(1)).toBe(POLL_MS);
});

test("a list of any number of pages is read no more often than one page polled every 3 seconds", () => {
  for (let pages = 1; pages <= 100; pages++) {
    const wait = listPollMs(pages);

    expect(wait).toBeGreaterThanOrEqual(POLL_MS);
    expect(pages * (MINUTE_MS / wait)).toBeLessThanOrEqual(ONE_PAGE_PER_MINUTE);
  }
});

test("whole polls fall in a minute, so no 60 second window holds one more than the others", () => {
  for (let pages = 1; pages <= ONE_PAGE_PER_MINUTE; pages++) {
    expect(Number.isInteger(MINUTE_MS / listPollMs(pages))).toBe(true);
  }
});
