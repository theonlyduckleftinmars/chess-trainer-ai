import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { aGame } from "@/test/fakeServer";
import {
  gameDatabase,
  gamesBackend,
  openGames,
  shownIds,
} from "@/test/gamesServer";
import { click } from "@/test/helpers";

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
});

const day = (n: number) => `2026-12-${String(n).padStart(2, "0")}T12:00:00Z`;
const played = (n: number, overrides: Record<string, unknown> = {}) =>
  aGame({ played_at: day(n), ...overrides });

function fiveGames() {
  return [1, 2, 3, 4, 5].map((n) => played(n));
}

test("shows one page and Show more asks for the page after the last row", async () => {
  const db = gameDatabase(fiveGames(), 2);
  const server = gamesBackend({ "GET /games": db.handler });
  await openGames();

  expect(shownIds()).toEqual(db.ids().slice(0, 2));
  expect(server.calls.at(-1)?.url.search).toBe("");
  click("Show more");

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(0, 4)));
  const asked = server.calls.at(-1)?.url.searchParams.get("cursor");
  expect(asked).toBe(`${day(4)}_${db.ids()[1]}`);
  click("Show more");

  await waitFor(() => expect(shownIds()).toEqual(db.ids()));
  expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
});

test("a page that is the only one has no Show more", async () => {
  const db = gameDatabase(fiveGames().slice(0, 2), 2);
  gamesBackend({ "GET /games": db.handler });
  await openGames();

  expect(shownIds()).toHaveLength(2);
  expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
});

test("while the next page loads the button waits, and focus moves to the first new row", async () => {
  const db = gameDatabase(fiveGames(), 2);
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  gamesBackend({
    "GET /games": async (call) => {
      if (call.url.searchParams.has("cursor")) await held;
      return db.handler(call);
    },
  });
  await openGames();

  click("Show more");

  const waiting = await screen.findByRole("button", { name: "Loading..." });
  expect((waiting as HTMLButtonElement).disabled).toBe(true);
  expect(shownIds()).toHaveLength(2);
  release();
  await waitFor(() => expect(shownIds()).toHaveLength(4));
  expect(document.activeElement).toBe(
    screen.getAllByRole("link", { name: /^Won as White/ })[2],
  );
  expect(screen.getByRole("button", { name: "Show more" })).toBeDefined();
});

test("Show more is busy while the next page loads and not after", async () => {
  const db = gameDatabase(fiveGames(), 2);
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  gamesBackend({
    "GET /games": async (call) => {
      if (call.url.searchParams.has("cursor")) await held;
      return db.handler(call);
    },
  });
  await openGames();
  expect(
    screen.getByRole("button", { name: "Show more" }).getAttribute("aria-busy"),
  ).toBeNull();

  click("Show more");

  const waiting = await screen.findByRole("button", { name: "Loading..." });
  expect(waiting.getAttribute("aria-busy")).toBe("true");
  release();
  await waitFor(() => expect(shownIds()).toHaveLength(4));
  expect(
    screen.getByRole("button", { name: "Show more" }).getAttribute("aria-busy"),
  ).toBeNull();
});

test("games added between pages leave no row lost or shown twice", async () => {
  const db = gameDatabase(fiveGames(), 2);
  gamesBackend({ "GET /games": db.handler });
  await openGames();
  const before = db.ids();
  expect(shownIds()).toEqual(before.slice(0, 2));

  const newest = played(9);
  const inTheUnseenRange = played(3, { time_class: "blitz" });
  db.add(newest);
  db.add(inTheUnseenRange);
  click("Show more");
  await waitFor(() => expect(shownIds()).toHaveLength(4));
  click("Show more");
  await waitFor(() => expect(shownIds()).toHaveLength(6));

  const shown = shownIds();
  expect(new Set(shown).size).toBe(shown.length);
  expect(shown).not.toContain(newest.id);
  expect(shown).toContain(inTheUnseenRange.id);
  expect(shown).toEqual(db.ids().filter((id) => id !== newest.id));
  for (const id of before) expect(shown).toContain(id);
});

async function otherTabsSyncBringsInAGame(db: ReturnType<typeof gameDatabase>) {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const arrived = played(9);
  db.add(arrived);
  act(() => focusManager.setFocused(false));
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  act(() => focusManager.setFocused(true));
  return arrived;
}

test("a game that another tab's sync brings in leaves no row lost or shown twice when the tab is shown again", async () => {
  const db = gameDatabase(fiveGames(), 2);
  gamesBackend({ "GET /games": db.handler });
  await openGames();
  click("Show more");
  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(0, 4)));

  const arrived = await otherTabsSyncBringsInAGame(db);

  await waitFor(() => expect(shownIds()[0]).toBe(arrived.id));
  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(0, 4)));
});

test("a game that arrives between two presses of Show more leaves no row lost or shown twice", async () => {
  const db = gameDatabase(fiveGames(), 2);
  gamesBackend({ "GET /games": db.handler });
  await openGames();
  click("Show more");
  await waitFor(() => expect(shownIds()).toHaveLength(4));
  const arrived = await otherTabsSyncBringsInAGame(db);
  await waitFor(() => expect(shownIds()[0]).toBe(arrived.id));
  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(0, 4)));

  click("Show more");

  await waitFor(() => expect(shownIds()).toEqual(db.ids()));
  expect(new Set(shownIds()).size).toBe(6);
  expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
});

test("the row that took the focus for a new page does not take it again when the list is read again", async () => {
  const db = gameDatabase(fiveGames(), 2);
  gamesBackend({ "GET /games": db.handler });
  await openGames();
  click("Show more");
  await waitFor(() => expect(shownIds()).toHaveLength(4));
  const links = () => screen.getAllByRole("link", { name: /^Won as White/ });
  expect(document.activeElement).toBe(links()[2]);
  (document.activeElement as HTMLElement).blur();

  const arrived = await otherTabsSyncBringsInAGame(db);
  await waitFor(() => expect(shownIds()[0]).toBe(arrived.id));

  expect(document.activeElement).toBe(document.body);
});
