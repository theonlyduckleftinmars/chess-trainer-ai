import { expect, test } from "vitest";
import type { Sync } from "@/lib/endpoints";
import { aSync } from "@/test/fakeServer";
import { syncAnnouncement, syncText } from "./syncText";

function sync(overrides: Record<string, unknown> = {}) {
  return aSync(overrides) as Sync;
}

test.each([
  [{ status: "queued" }, 0, "Waiting to start."],
  [
    { status: "running", imported_count: 34 },
    0,
    "Importing... 34 games so far.",
  ],
  [{ status: "running", imported_count: 1 }, 0, "Importing... 1 game so far."],
  [
    { status: "running", imported_count: 34, skipped_count: 6 },
    0,
    "Importing... 34 games so far. 6 skipped: no rating or not standard chess.",
  ],
  [
    { status: "done", imported_count: 100, skipped_count: 6 },
    4,
    "Imported your newest 100 games. 4 games are being reviewed. 6 skipped: no rating or not standard chess.",
  ],
  [
    { status: "done", imported_count: 100 },
    0,
    "Imported your newest 100 games.",
  ],
  [
    { status: "done", imported_count: 3 },
    2,
    "Imported your newest 3 games. 2 games are being reviewed.",
  ],
  [
    { status: "done", imported_count: 1 },
    1,
    "Imported your newest game. 1 game is being reviewed.",
  ],
  [
    { status: "done", imported_count: 0 },
    0,
    "No new rated standard games found. Play one, then press Sync.",
  ],
  [
    { status: "done", imported_count: 0, skipped_count: 2 },
    0,
    "No new rated standard games found. Play one, then press Sync. 2 skipped: no rating or not standard chess.",
  ],
])("%j with %j reviewing reads: %s", (overrides, reviewing, text) => {
  expect(syncText(sync(overrides), reviewing)).toBe(text);
});

test("announces a running or queued import, and the end only after seeing it end", () => {
  expect(syncAnnouncement(sync({ status: "queued" }), 0)).toBe(
    "Importing your games.",
  );
  expect(syncAnnouncement(sync({ status: "running" }), 0)).toBe(
    "Importing your games.",
  );
  const done = sync({ status: "done", imported_count: 9 });
  expect(syncAnnouncement(done, 0)).toBe("");
  expect(syncAnnouncement(done, 1)).toBe("Import finished: 9 games imported.");
});

test("says nothing about a failed import, which has its own alert", () => {
  expect(syncAnnouncement(sync({ status: "failed" }), 1)).toBe("");
  expect(syncAnnouncement(null, 1)).toBe("");
  expect(syncAnnouncement(undefined, 0)).toBe("");
});
