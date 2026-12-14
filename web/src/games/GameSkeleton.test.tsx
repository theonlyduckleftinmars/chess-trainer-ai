import { act, screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { aGame, aGoal, aSync, page, reply } from "@/test/fakeServer";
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

const NO_STAND_IN = 'ul[aria-hidden="true"]';

async function holdOne(held: "goals" | "sync") {
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  gamesBackend({
    "GET /goals": async () => {
      if (held === "goals") await gate;
      return reply([aGoal()]);
    },
    "GET /syncs/latest": async () => {
      if (held === "sync") await gate;
      return reply(aSync({ status: "done", imported_count: 3 }));
    },
    "GET /games": () => new Promise(() => undefined),
  });
  void openGames().catch(() => undefined);
  const words = await screen.findByText("Loading your games...");
  return { words, release };
}

test("the rows wait for the goals: with the latest sync in and shown, there is still no stand-in", async () => {
  const { words, release } = await holdOne("goals");

  await screen.findByText("Imported your newest 3 games.");
  expect(document.querySelector(NO_STAND_IN)).toBeNull();
  expect(words.nextElementSibling).toBeNull();

  release();
  await screen.findByRole("list", { name: "Review goals" });
  await waitFor(() => skeletonAfter(words));
});

test("the rows wait for the latest sync: with the goals in and shown, there is still no stand-in", async () => {
  const { words, release } = await holdOne("sync");

  await screen.findByRole("list", { name: "Review goals" });
  expect(document.querySelector(NO_STAND_IN)).toBeNull();
  expect(words.nextElementSibling).toBeNull();

  release();
  await screen.findByText("Imported your newest 3 games.");
  await waitFor(() => skeletonAfter(words));
});

test("a new filter swaps the rows for the stand-in without reading the goals again", async () => {
  const server = gamesBackend({
    "GET /games": (call) =>
      call.url.searchParams.get("color") === "black"
        ? new Promise(() => undefined)
        : page([aGame()]),
  });
  const router = await openGames();
  const before = server.count("GET /goals");
  expect(before).toBe(1);

  await act(() =>
    router.navigate({ to: "/games", search: { color: "black" } }),
  );

  await screen.findByText("Loading your games...");
  await waitFor(() =>
    expect(document.querySelector(NO_STAND_IN)).not.toBeNull(),
  );
  expect(server.count("GET /goals")).toBe(before);
});

test("on a phone the side cards wait for the first list answer, so the rows arriving do not push them down", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  gamesBackend({
    "GET /games": async () => {
      await held;
      return page([aGame()]);
    },
  });
  const opened = openGames();

  const side = await screen.findByRole("complementary", {
    name: "Goals, accounts and puzzles",
  });
  expect(side.classList.contains("max-lg:hidden")).toBe(true);

  release();
  await opened;
  await screen.findByRole("region", { name: "Games" });
  expect(side.classList.contains("max-lg:hidden")).toBe(false);
});
