import { focusManager } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { aGame, page } from "@/test/fakeServer";
import {
  gameDatabase,
  gamesBackend,
  openGames,
  shownIds,
} from "@/test/gamesServer";
import { clickLink } from "@/test/helpers";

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

const pager = () =>
  screen.getByRole("navigation", { name: "Pages of your games" });
const previous = () =>
  within(pager()).getByRole("link", { name: "Go to previous page" });
const next = () =>
  within(pager()).getByRole("link", { name: "Go to next page" });
const firstRow = () =>
  screen.getAllByRole("link", { name: /^Won as White/ })[0];

function asked(server: ReturnType<typeof gamesBackend>) {
  return server.calls
    .filter((call) => call.key === "GET /games")
    .map((call) => call.url.searchParams.get("page"));
}

test("page 1 reads page 1, says which page of how many, and has no way back", async () => {
  const db = gameDatabase(fiveGames(), 2);
  const server = gamesBackend({ "GET /games": db.handler });
  await openGames();

  expect(shownIds()).toEqual(db.ids().slice(0, 2));
  expect(asked(server)).toEqual(["1"]);
  expect(
    server.calls.map((call) => call.url.searchParams.get("limit")),
  ).toContain("7");
  expect(pager().textContent).toContain("Page 1 of 3");
  expect(next().getAttribute("href")).toBe("/games?page=2");
  expect(previous().hasAttribute("href")).toBe(false);
  expect(previous().getAttribute("aria-disabled")).toBe("true");
});

test("Next opens the next page, puts it in the address and moves the focus to its first row", async () => {
  const db = gameDatabase(fiveGames(), 2);
  const server = gamesBackend({ "GET /games": db.handler });
  const router = await openGames();

  clickLink("Go to next page");

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  expect(asked(server)).toEqual(["1", "2"]);
  expect(router.state.location.search).toEqual({ page: 2 });
  expect(pager().textContent).toContain("Page 2 of 3");
  expect(document.activeElement).toBe(firstRow());
  expect(previous().getAttribute("href")).toBe("/games");
  expect(next().getAttribute("href")).toBe("/games?page=3");
});

test("Previous goes back a page and leaves page 1 out of the address", async () => {
  const db = gameDatabase(fiveGames(), 2);
  const server = gamesBackend({ "GET /games": db.handler });
  const router = await openGames("/games?page=2");
  expect(asked(server)).toEqual(["2"]);

  clickLink("Go to previous page");

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(0, 2)));
  expect(router.state.location.search).toEqual({});
  expect(router.state.location.href).toBe("/games");
  expect(document.activeElement).toBe(firstRow());
});

test("Back returns to the page before and leaves the focus where it was", async () => {
  const db = gameDatabase(fiveGames(), 2);
  const server = gamesBackend({ "GET /games": db.handler });
  const router = await openGames();
  clickLink("Go to next page");
  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  clickLink("Go to next page");
  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(4)));

  await act(async () => router.history.back());

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  expect(router.state.location.search).toEqual({ page: 2 });
  expect(pager().textContent).toContain("Page 2 of 3");
  expect(document.activeElement).not.toBe(firstRow());
  expect(asked(server)).toEqual(["1", "2", "3", "2"]);
});

test("the last page has no Next and says so in words", async () => {
  const db = gameDatabase(fiveGames(), 2);
  gamesBackend({ "GET /games": db.handler });
  await openGames("/games?page=3");

  expect(shownIds()).toEqual(db.ids().slice(4));
  expect(pager().textContent).toContain("Page 3 of 3");
  expect(next().hasAttribute("href")).toBe(false);
  expect(next().getAttribute("aria-disabled")).toBe("true");
  expect(previous().getAttribute("href")).toBe("/games?page=2");
});

test("page 25 of 25 reads as it should", async () => {
  gamesBackend({
    "GET /games": () => page([aGame()], { page: 25, total: 175 }),
  });
  await openGames("/games?page=25");

  expect(pager().textContent).toContain("Page 25 of 25");
  expect(next().getAttribute("aria-disabled")).toBe("true");
});

test.each([
  "/games",
  "/games?page=2",
  "/games?page=3",
  "/games?color=white&page=2",
])(
  "neither Previous nor Next is ever the current page, at %s",
  async (address) => {
    const db = gameDatabase(fiveGames(), 2);
    gamesBackend({ "GET /games": db.handler });
    await openGames(address);

    for (const link of [previous(), next()]) {
      expect(link.hasAttribute("aria-current")).toBe(false);
      expect(link.hasAttribute("data-status")).toBe(false);
    }
    expect(pager().querySelector("[aria-current]")).toBeNull();
  },
);

test("one page of games, or none, has no page links", async () => {
  const db = gameDatabase(fiveGames().slice(0, 2), 2);
  gamesBackend({ "GET /games": db.handler });
  await openGames();

  expect(shownIds()).toHaveLength(2);
  expect(
    screen.queryByRole("navigation", { name: "Pages of your games" }),
  ).toBeNull();
});

test("the old rows stay while the next page loads, with the page asked for and a status", async () => {
  const db = gameDatabase(fiveGames(), 2);
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  gamesBackend({
    "GET /games": async (call) => {
      if (call.url.searchParams.get("page") === "2") await held;
      return db.handler(call);
    },
  });
  await openGames();
  const before = shownIds();
  const status = () =>
    screen
      .getAllByRole("status")
      .map((node) => node.textContent)
      .filter(Boolean);
  expect(status()).toEqual([]);

  clickLink("Go to next page");

  await waitFor(() => expect(status()).toEqual(["Loading page 2..."]));
  expect(shownIds()).toEqual(before);
  expect(screen.queryByText("Loading your games...")).toBeNull();
  expect(pager().textContent).toContain("Page 2 of 3");
  expect(next().hasAttribute("aria-busy")).toBe(false);
  release();
  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  expect(status()).toEqual([]);
  expect(document.activeElement).toBe(firstRow());
});

test("a page opened from the address keeps the focus where it was", async () => {
  const db = gameDatabase(fiveGames(), 2);
  gamesBackend({ "GET /games": db.handler });
  await openGames("/games?page=2");

  expect(document.activeElement).not.toBe(firstRow());
  expect(document.activeElement?.tagName).toBe("H1");
});

test("a control-click on Next takes no focus when the page is opened some other way", async () => {
  const db = gameDatabase(fiveGames(), 2);
  gamesBackend({ "GET /games": db.handler });
  const router = await openGames();

  fireEvent.click(next(), { ctrlKey: true });
  await act(async () => router.navigate({ to: "/games", search: { page: 2 } }));

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  expect(document.activeElement).not.toBe(firstRow());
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

test("a game that another tab's sync brings in shifts the rows of the page shown, which is read again in place", async () => {
  const db = gameDatabase(fiveGames(), 2);
  const server = gamesBackend({ "GET /games": db.handler });
  const router = await openGames("/games?page=2");
  const before = shownIds();

  await otherTabsSyncBringsInAGame(db);

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  expect(shownIds()).not.toEqual(before);
  expect(shownIds()[1]).toBe(before[0]);
  expect(new Set(shownIds()).size).toBe(2);
  expect(router.state.location.search).toEqual({ page: 2 });
  expect(asked(server)).toEqual(["2", "2"]);
});

test("the row that took the focus for a new page does not take it again when the list is read again", async () => {
  const db = gameDatabase(fiveGames(), 2);
  gamesBackend({ "GET /games": db.handler });
  await openGames();
  clickLink("Go to next page");
  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  expect(document.activeElement).toBe(firstRow());
  (document.activeElement as HTMLElement).blur();

  await otherTabsSyncBringsInAGame(db);
  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));

  expect(document.activeElement).toBe(document.body);
});

test("a page past the end says so and offers the last page, and the link takes the focus to its first row", async () => {
  const db = gameDatabase(fiveGames(), 2);
  const server = gamesBackend({ "GET /games": db.handler });
  await openGames("/games?page=30");

  expect(screen.getByText(/^There's no page 30\./)).toBeDefined();
  expect(
    screen.queryByRole("navigation", { name: "Pages of your games" }),
  ).toBeNull();
  expect(screen.queryByText("No games yet.")).toBeNull();
  expect(
    screen.getByRole("link", { name: "Go to page 3" }).getAttribute("href"),
  ).toBe("/games?page=3");

  clickLink("Go to page 3");

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(4)));
  expect(document.activeElement).toBe(firstRow());
  expect(asked(server)).toEqual(["30", "3"]);
});

test.each([
  ["/games?page=30", 14, "Go to page 2"],
  ["/games?page=2", 5, "Go to page 1"],
  ["/games?color=white&page=9", 5, "Go to page 1"],
  ["/games?color=white&page=9", 14, "Go to page 2"],
])(
  "the link past the end, at %s, is never marked as the current page",
  async (address, total, name) => {
    const page_ = Number(/page=(\d+)/.exec(address)?.[1]);
    gamesBackend({
      "GET /games": () => page([], { page: page_, total }),
    });
    await openGames(address);

    const link = screen.getByRole("link", { name });
    expect(link.hasAttribute("aria-current")).toBe(false);
    expect(link.hasAttribute("data-status")).toBe(false);
  },
);

test.each([
  ["/games?page=30", "Go to page 3", "3", 5],
  ["/games?page=9", "Go to page 1", "1", 2],
])(
  "while the page that the link past the end names loads, the region says loading and not what the old empty page said, from %s",
  async (address, name, target, count) => {
    const db = gameDatabase(
      Array.from({ length: count }, (_, n) => played(n + 1)),
      2,
    );
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    gamesBackend({
      "GET /games": async (call) => {
        if (call.url.searchParams.get("page") === target) await held;
        return db.handler(call);
      },
    });
    await openGames(address);
    expect(screen.getByText(/^There's no page/)).toBeDefined();

    clickLink(name);

    await screen.findByText("Loading your games...");
    expect(screen.queryByText(/^There's no page/)).toBeNull();
    expect(screen.queryByText("No games yet.")).toBeNull();
    expect(screen.queryByRole("link", { name: /^Go to page/ })).toBeNull();
    release();
    await waitFor(() => expect(shownIds().length).toBeGreaterThan(0));
    expect(screen.queryByText(/^There's no page/)).toBeNull();
    expect(document.activeElement).toBe(firstRow());
  },
);

test("a page past the end with no games at all is the empty list, with no page to go to", async () => {
  gamesBackend({ "GET /games": () => page([], { page: 3, total: 0 }) });
  await openGames("/games?page=3");

  expect(screen.getByText("No games yet.")).toBeDefined();
  expect(screen.queryByRole("link", { name: /^Go to page/ })).toBeNull();
  expect(document.body.textContent).not.toContain("page 0");
  expect(screen.queryByText(/^There's no page/)).toBeNull();
});

test("a page past the end of a filter keeps the filter and Show all games", async () => {
  gamesBackend({ "GET /games": () => page([], { page: 9, total: 14 }) });
  await openGames("/games?opening=Made%20Up%20Gambit&page=9");

  expect(screen.getByText(/^There's no page 9\./)).toBeDefined();
  expect(screen.getByRole("link", { name: "Go to page 2" })).toBeDefined();
  expect(screen.getByText(/^Filtered by: this opening/)).toBeDefined();
  expect(screen.getByRole("link", { name: "Show all games" })).toBeDefined();
  expect(screen.queryByText("No games match this filter.")).toBeNull();
  expect(document.body.textContent).not.toContain("Made Up Gambit");
});

test("the rows that came are shown whatever the total says", async () => {
  gamesBackend({
    "GET /games": () => page([aGame(), aGame()], { page: 1, total: 0 }),
  });
  await openGames();

  expect(shownIds()).toHaveLength(2);
  expect(
    screen.queryByRole("navigation", { name: "Pages of your games" }),
  ).toBeNull();
});

test("rows past what the total counts keep their page, with a way back and none forward", async () => {
  gamesBackend({
    "GET /games": () => page([aGame()], { page: 2, total: 14 }),
  });
  await openGames("/games?page=2");

  expect(shownIds()).toHaveLength(1);
  expect(pager().textContent).toContain("Page 2 of 2");
  expect(previous().getAttribute("href")).toBe("/games");
  expect(next().getAttribute("aria-disabled")).toBe("true");
});

test.each([
  ["/games?page=0", "1"],
  ["/games?page=-2", "1"],
  ["/games?page=501", "1"],
  ["/games?page=abc", "1"],
  ["/games?page=1.5", "1"],
  ["/games?page=", "1"],
  ["/games?page=1", "1"],
  ["/games?page=500", "500"],
])("the address %s asks the API for page %s", async (address, expected) => {
  const server = gamesBackend({
    "GET /games": () => page([], { page: Number(expected), total: 0 }),
  });
  await openGames(address);

  expect(asked(server)).toEqual([expected]);
});

test("rows of another filter do not stay on screen while a new filter loads", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const filtered = [played(2, { opening: { eco: "B90", name: "Sicilian" } })];
  gamesBackend({
    "GET /games": async (call) => {
      if (call.url.searchParams.has("color")) return page(filtered);
      await held;
      return page([played(1), played(2)]);
    },
  });
  await openGames("/games?color=white");
  expect(shownIds()).toEqual([filtered[0].id]);

  clickLink("Show all games");

  await screen.findByText("Loading your games...");
  expect(screen.queryByRole("region", { name: "Games" })).toBeNull();
  release();
  await waitFor(() => expect(shownIds()).toHaveLength(2));
});
