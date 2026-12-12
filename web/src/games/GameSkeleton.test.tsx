import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { aGame, aGoal, reply } from "@/test/fakeServer";
import {
  gameDatabase,
  gamesBackend,
  openGames,
  shownIds,
} from "@/test/gamesServer";
import { clickLink } from "@/test/helpers";
import { skeletonAfter } from "@/test/skeleton";

const day = (n: number) => `2026-12-${String(n).padStart(2, "0")}T12:00:00Z`;
const played = (n: number) => aGame({ played_at: day(n) });

test("the first load keeps its words and adds three static rows that assistive technology skips, and a page change adds none over the old rows", async () => {
  const db = gameDatabase([1, 2, 3, 4, 5].map(played), 2);
  let release = () => {};
  const first = new Promise<void>((resolve) => (release = resolve));
  let releaseSecond = () => {};
  const second = new Promise<void>((resolve) => (releaseSecond = resolve));
  gamesBackend({
    "GET /games": async (call) => {
      await (call.url.searchParams.get("page") === "2" ? second : first);
      return db.handler(call);
    },
  });
  const opened = openGames();

  const words = await screen.findByText("Loading your games...");
  expect(words.getAttribute("role")).toBe("status");
  const skeleton = await waitFor(() => skeletonAfter(words));
  expect(skeleton.querySelectorAll("li")).toHaveLength(3);
  expect(screen.queryByRole("region", { name: "Games" })).toBeNull();

  release();
  await opened;
  await screen.findByRole("region", { name: "Games" });
  expect(shownIds()).toEqual(db.ids().slice(0, 2));
  expect(skeleton.isConnected).toBe(false);

  clickLink("Go to next page");

  await screen.findByText("Loading page 2...");
  expect(shownIds()).toEqual(db.ids().slice(0, 2));
  expect(document.querySelector('ul[aria-hidden="true"]')).toBeNull();
  releaseSecond();
});

test("the rows wait for the goals and the latest sync, so nothing above moves them", async () => {
  let releaseGoals = () => {};
  const goals = new Promise<void>((resolve) => (releaseGoals = resolve));
  let releaseSync = () => {};
  const sync = new Promise<void>((resolve) => (releaseSync = resolve));
  gamesBackend({
    "GET /goals": async () => {
      await goals;
      return reply([aGoal()]);
    },
    "GET /syncs/latest": async () => {
      await sync;
      return reply(null);
    },
    "GET /games": () => new Promise(() => undefined),
  });
  void openGames().catch(() => undefined);
  const words = await screen.findByText("Loading your games...");
  expect(words.nextElementSibling?.getAttribute("aria-hidden")).not.toBe(
    "true",
  );

  releaseGoals();
  await waitFor(() =>
    expect(words.nextElementSibling?.getAttribute("aria-hidden")).not.toBe(
      "true",
    ),
  );
  releaseSync();

  await waitFor(() => skeletonAfter(words));
});
