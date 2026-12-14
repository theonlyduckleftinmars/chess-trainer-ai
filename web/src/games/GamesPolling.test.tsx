import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import {
  aGame,
  aGoal,
  aSync,
  chesscomAccount,
  failure,
  page,
  reply,
  type Call,
} from "@/test/fakeServer";
import {
  gameDatabase,
  gamesBackend,
  openGames,
  shownIds,
} from "@/test/gamesServer";
import { reviewGoals } from "@/test/goalItems";
import { click, clickLink } from "@/test/helpers";
import { lineText } from "@/test/lineText";
import { POLL_MS, RATINGS_LAND_MS } from "@/lib/polling";

const inList = () => within(screen.getByRole("region", { name: "Games" }));

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
});

const REVIEWING = { analysis_status: "running" } as const;
const MISTAKES = { inaccuracy: 0, mistake: 2, blunder: 1 };
const day = (n: number) => `2026-12-${String(n).padStart(2, "0")}T12:00:00Z`;

function advance(ms: number) {
  return act(() => vi.advanceTimersByTimeAsync(ms));
}

function statuses() {
  return screen
    .getAllByRole("status")
    .map((node) => node.textContent)
    .filter(Boolean);
}

function pagesAsked(server: ReturnType<typeof gamesBackend>) {
  return server.calls
    .filter((call) => call.key === "GET /games")
    .map((call) => call.url.searchParams.get("page"));
}

function pagesWithReviewsOnTheFirst(count: number) {
  const games = Array.from({ length: count }, (_, index) =>
    aGame({ played_at: day(count - index) }),
  );
  return (call: Call) => {
    const asked = Number(call.url.searchParams.get("page"));
    return page([games[asked - 1]], {
      limit: 1,
      page: asked,
      total: count,
      reviewing: 1,
    });
  };
}

function runningSync(counts: Record<string, unknown> = {}) {
  return aSync({ status: "running", ...counts });
}

test("polls the sync every 3 seconds while it runs and stops when it is done", async () => {
  let imported = 0;
  const server = gamesBackend({
    "GET /syncs/latest": () =>
      reply(
        imported >= 9
          ? aSync({ status: "done", imported_count: imported })
          : runningSync({ imported_count: imported }),
      ),
  });
  await openGames();
  await screen.findByText("Importing... 0 games so far.");
  expect(server.count("GET /syncs/latest")).toBe(1);

  imported = 3;
  await advance(3000);
  await screen.findByText("Importing... 3 games so far.");
  imported = 9;
  await advance(3000);
  await screen.findByText("Imported your newest 9 games.");
  expect(server.count("GET /syncs/latest")).toBe(3);

  await advance(30_000);
  expect(server.count("GET /syncs/latest")).toBe(3);
});

test("does not poll a sync that is already done or failed, or when there is none", async () => {
  const server = gamesBackend({
    "GET /syncs/latest": () =>
      reply(aSync({ status: "failed", error_code: "site_busy" })),
  });
  await openGames();

  await advance(30_000);

  expect(server.count("GET /syncs/latest")).toBe(1);
  expect(server.count("GET /games")).toBe(1);
});

test("polling the sync pauses in a hidden tab and fetches once when the tab is shown again", async () => {
  const server = gamesBackend({
    "GET /syncs/latest": () => reply(runningSync()),
  });
  await openGames();
  expect(server.count("GET /syncs/latest")).toBe(1);

  act(() => focusManager.setFocused(false));
  await advance(15_000);
  expect(server.count("GET /syncs/latest")).toBe(1);

  act(() => focusManager.setFocused(true));
  await waitFor(() => expect(server.count("GET /syncs/latest")).toBe(2));
  await advance(100);
  expect(server.count("GET /syncs/latest")).toBe(2);
  await advance(3000);
  expect(server.count("GET /syncs/latest")).toBe(3);
});

test("gives up on the sync after three failed polls in a row and polls again after Try again", async () => {
  let up = true;
  const server = gamesBackend({
    "GET /syncs/latest": () =>
      up
        ? reply(runningSync({ imported_count: 2 }))
        : failure(503, "service_unavailable", "req-poll"),
  });
  await openGames();
  await screen.findByText("Importing... 2 games so far.");
  up = false;

  await advance(3000);
  await advance(3000);
  expect(screen.queryByRole("alert")).toBeNull();
  await advance(3000);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-poll");
  const attempts = server.count("GET /syncs/latest");
  expect(attempts).toBe(4);
  await advance(30_000);
  expect(server.count("GET /syncs/latest")).toBe(attempts);

  up = true;
  click("Try again");
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  await advance(3000);
  expect(server.count("GET /syncs/latest")).toBe(attempts + 2);
});

test("a review that is running is polled every 3 seconds, updates its row when done and stops", async () => {
  let game = aGame(REVIEWING);
  const server = gamesBackend({ "GET /games": () => page([game]) });
  await openGames();
  expect(screen.getByText("Reviewing…")).toBeDefined();
  expect(server.count("GET /games")).toBe(1);

  await advance(3000);
  expect(server.count("GET /games")).toBe(2);
  game = { ...game, analysis_status: "done", counts: MISTAKES };
  await advance(3000);

  await inList().findByText(lineText("2 mistakes, 1 blunder"));
  expect(screen.queryByText("Reviewing…")).toBeNull();
  const polls = server.count("GET /games");
  expect(polls).toBe(3);
  await advance(30_000);
  expect(server.count("GET /games")).toBe(polls);
});

test("a queued review that then fails shows its message and stops polling", async () => {
  let game = aGame({ analysis_status: "queued" });
  const server = gamesBackend({ "GET /games": () => page([game]) });
  await openGames();
  expect(screen.getByText("Waiting for review")).toBeDefined();

  game = {
    ...game,
    analysis_status: "failed",
    analysis_error: "position_timed_out",
  };
  await advance(3000);

  await screen.findByText("Review failed.");
  expect(
    screen.getByText("One position took too long to review. Try again."),
  ).toBeDefined();
  await advance(30_000);
  expect(server.count("GET /games")).toBe(2);
});

test("a review anywhere in the account is polled by reading only the page shown, every 3 seconds, and the polling stops with the last review", async () => {
  let reviewing = 1;
  const handler = pagesWithReviewsOnTheFirst(3);
  const server = gamesBackend({
    "GET /games": (call) => {
      const answer = handler(call);
      return reviewing === 1
        ? answer
        : page([aGame()], { limit: 1, page: 2, total: 3, reviewing });
    },
  });
  await openGames("/games?page=2");
  expect(pagesAsked(server)).toEqual(["2"]);

  await advance(3000);
  await advance(3000);
  expect(pagesAsked(server)).toEqual(["2", "2", "2"]);
  reviewing = 0;
  await advance(3000);
  expect(pagesAsked(server)).toEqual(["2", "2", "2", "2"]);
  await advance(30_000);

  expect(pagesAsked(server)).toEqual(["2", "2", "2", "2"]);
});

test("a review started on page 2 marks its row as waiting and is polled on page 2", async () => {
  const game = aGame();
  const server = gamesBackend({
    "GET /games": () => page([game], { page: 2, total: 8 }),
    [`POST /games/${game.id}/analysis`]: () =>
      reply({ id: game.id, analysis_status: "queued" }, 202),
  });
  await openGames("/games?page=2");
  click("Review: Won as White, Rapid, 850 vs 872, Dec 7");
  await screen.findByText("Waiting for review");
  expect(pagesAsked(server)).toEqual(["2"]);

  await advance(3000);

  expect(pagesAsked(server)).toEqual(["2", "2"]);
});

test("a review in progress is polled when a Review is pressed, without reloading the page first", async () => {
  const game = aGame();
  const server = gamesBackend({
    "GET /games": () => page([game]),
    [`POST /games/${game.id}/analysis`]: () =>
      reply({ id: game.id, analysis_status: "queued" }, 202),
  });
  await openGames();
  click("Review: Won as White, Rapid, 850 vs 872, Dec 7");
  await screen.findByText("Waiting for review");
  expect(server.count("GET /games")).toBe(1);

  await advance(3000);

  expect(server.count("GET /games")).toBe(2);
});

test("a reread asked before a Review was pressed does not undo it, and the row is polled", async () => {
  const game = aGame();
  let release = () => {};
  const old = new Promise<void>((resolve) => (release = resolve));
  let reads = 0;
  let status = "none";
  const server = gamesBackend({
    "GET /games": async () => {
      reads += 1;
      if (reads !== 2) return page([{ ...game, analysis_status: status }]);
      await old;
      return page([game]);
    },
    [`POST /games/${game.id}/analysis`]: () => {
      status = "queued";
      return reply({ id: game.id, analysis_status: "queued" }, 202);
    },
  });
  await openGames();
  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));
  await waitFor(() => expect(server.count("GET /games")).toBe(2));
  click("Review: Won as White, Rapid, 850 vs 872, Dec 7");
  await screen.findByText("Waiting for review");

  release();
  await advance(100);

  expect(screen.getByText("Waiting for review")).toBeDefined();
  await advance(3000);
  expect(server.count("GET /games")).toBe(3);
});

test("polling the reviews pauses in a hidden tab and the first page is fetched once when it is shown again", async () => {
  const server = gamesBackend({
    "GET /games": () => page([aGame(REVIEWING)]),
  });
  await openGames();

  act(() => focusManager.setFocused(false));
  await advance(15_000);
  expect(server.count("GET /games")).toBe(1);

  act(() => focusManager.setFocused(true));
  await waitFor(() => expect(server.count("GET /games")).toBe(2));
  await advance(100);
  expect(server.count("GET /games")).toBe(2);
  await advance(3000);
  expect(server.count("GET /games")).toBe(3);
});

test("showing the tab again reads the page shown, once", async () => {
  const db = gameDatabase(
    [1, 2, 3].map((n) => aGame({ played_at: day(n) })),
    2,
  );
  const server = gamesBackend({ "GET /games": db.handler });
  await openGames("/games?page=2");
  const asked = pagesAsked(server).length;

  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));
  await advance(100);

  expect(pagesAsked(server).slice(asked)).toEqual(["2"]);
});

test("gives up on the reviews after three failed polls, keeps the rows and polls again after Try again", async () => {
  let up = true;
  let game = aGame(REVIEWING);
  const server = gamesBackend({
    "GET /games": () =>
      up ? page([game]) : failure(503, "service_unavailable", "req-reviews"),
  });
  await openGames();
  up = false;

  await advance(3000);
  await advance(3000);
  await advance(3000);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-reviews");
  expect(screen.getByText("Reviewing…")).toBeDefined();
  const attempts = server.count("GET /games");
  expect(attempts).toBe(4);
  await advance(30_000);
  expect(server.count("GET /games")).toBe(attempts);

  up = true;
  game = { ...game, analysis_status: "done", counts: MISTAKES };
  click("Try again");

  await inList().findByText(lineText("2 mistakes, 1 blunder"));
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a first page that keeps failing shows the failure after three tries and Try again loads it", async () => {
  let up = false;
  const server = gamesBackend({
    "GET /games": () =>
      up ? page([aGame()]) : failure(503, "service_unavailable", "req-first"),
  });
  await openGames().catch(() => undefined);
  await screen.findByText("Loading your games...");

  await advance(6000);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-first");
  expect(server.count("GET /games")).toBe(3);
  expect(screen.queryByText("No games yet.")).toBeNull();
  up = true;
  click("Try again");

  await screen.findByRole("link", { name: /^Won as White/ });
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a page that fails to load shows the failure with Try again, which loads it", async () => {
  const db = gameDatabase(
    [1, 2, 3].map((n) => aGame({ played_at: day(n) })),
    2,
  );
  let up = false;
  gamesBackend({
    "GET /games": (call) =>
      call.url.searchParams.get("page") === "1" || up
        ? db.handler(call)
        : failure(503, "service_unavailable", "req-next"),
  });
  await openGames();
  clickLink("Go to next page");

  await advance(6000);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-next");
  expect(screen.queryByRole("link", { name: /^Won as White/ })).toBeNull();
  up = true;
  click("Try again");

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2)));
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a sync that finishes brings in its games and reads the page shown again, on the same page", async () => {
  const db = gameDatabase(
    [1, 2, 3, 4, 5].map((n) => aGame({ played_at: day(n) })),
    2,
  );
  let sync = aSync({ status: "done", imported_count: 5 });
  const server = gamesBackend({
    "GET /syncs/latest": () => reply(sync),
    "GET /games": db.handler,
    "POST /syncs": () => {
      sync = aSync({ status: "running", imported_count: 0 });
      return reply(sync, 202);
    },
  });
  const router = await openGames("/games?page=2");
  const imported = aGame({ played_at: day(9) });
  const late = aGame({ played_at: day(1).replace("12:00", "13:00") });

  const asked = pagesAsked(server).length;
  click("Sync chess.com");
  await screen.findByText("Importing... 0 games so far.");
  db.add(imported);
  db.add(late);
  sync = aSync({ status: "done", imported_count: 2 });
  await advance(3000);

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  expect(shownIds()).not.toContain(imported.id);
  expect(new Set(shownIds()).size).toBe(2);
  expect(pagesAsked(server).slice(asked)).toEqual(["2"]);
  expect(router.state.location.search).toEqual({ page: 2 });
});

test.each([
  ["finds nothing new", { status: "done", imported_count: 0 }],
  [
    "fails before it stores a game",
    { status: "failed", error_code: "site_unavailable", imported_count: 0 },
  ],
])("a sync that %s leaves the page shown as it is", async (_, ended) => {
  const db = gameDatabase(
    [1, 2, 3, 4, 5].map((n) => aGame({ played_at: day(n) })),
    2,
  );
  let sync = aSync({ status: "done", imported_count: 5 });
  const server = gamesBackend({
    "GET /syncs/latest": () => reply(sync),
    "GET /games": db.handler,
    "POST /syncs": () => {
      sync = aSync({ status: "running" });
      return reply(sync, 202);
    },
  });
  await openGames("/games?page=2");
  const before = shownIds();

  const asked = pagesAsked(server).length;
  click("Sync chess.com");
  await screen.findByText("Importing... 0 games so far.");
  sync = aSync(ended);
  await advance(3000);

  await waitFor(() =>
    expect(screen.queryByText("Importing... 0 games so far.")).toBeNull(),
  );
  expect(shownIds()).toEqual(before);
  expect(pagesAsked(server).slice(asked)).toEqual([]);
});

test("a sync that finishes updates when the account was last imported", async () => {
  let syncedAt: string | null = null;
  let sync = runningSync({ imported_count: 3 });
  const server = gamesBackend({
    "GET /chess-accounts": () =>
      reply([{ ...chesscomAccount, last_synced_at: syncedAt }]),
    "GET /syncs/latest": () => reply(sync),
  });
  await openGames();
  expect(screen.getByText("Not imported yet")).toBeDefined();
  const asked = server.count("GET /chess-accounts");

  syncedAt = new Date().toISOString();
  sync = aSync({ status: "done", imported_count: 3 });
  await advance(3000);

  await screen.findByText("Imported just now");
  expect(server.count("GET /chess-accounts")).toBe(asked + 1);
});

test("a sync that finishes reads the goals again, and once more after the ratings have landed", async () => {
  let goal = aGoal({ current_rating: 850 });
  let sync = runningSync();
  const server = gamesBackend({
    "GET /goals": () => reply([goal]),
    "GET /syncs/latest": () => reply(sync),
  });
  await openGames();
  const asked = server.count("GET /goals");
  expect(reviewGoals()).toEqual(["chess.com Rapid 850 to 1000"]);

  sync = aSync({ status: "done" });
  await advance(POLL_MS);
  await waitFor(() => expect(server.count("GET /goals")).toBe(asked + 1));
  expect(reviewGoals()).toEqual(["chess.com Rapid 850 to 1000"]);

  goal = aGoal({
    current_rating: 1512,
    rating_synced_at: new Date().toISOString(),
  });
  await advance(RATINGS_LAND_MS);

  await waitFor(() =>
    expect(reviewGoals()).toEqual(["chess.com Rapid 1512 to 1000"]),
  );
  expect(server.count("GET /goals")).toBe(asked + 2);
});

test("a sync that fails also reads the page shown again, because it may have brought in games", async () => {
  const db = gameDatabase(
    [1, 2, 3].map((n) => aGame({ played_at: day(n) })),
    2,
  );
  let sync = runningSync();
  gamesBackend({
    "GET /syncs/latest": () => reply(sync),
    "GET /games": db.handler,
  });
  await openGames();
  const brought = aGame({ played_at: day(8) });
  db.add(brought);
  sync = aSync({
    status: "failed",
    error_code: "site_unavailable",
    imported_count: 1,
  });

  await advance(3000);

  await waitFor(() => expect(shownIds()[0]).toBe(brought.id));
  expect(screen.getByRole("alert").textContent).toContain(
    "The site isn't answering.",
  );
});

test("announces the start and the end of the import, not every poll, and nothing for one that finished before the page opened", async () => {
  let imported = 0;
  gamesBackend({
    "GET /syncs/latest": () =>
      reply(
        imported >= 9
          ? aSync({ status: "done", imported_count: imported })
          : runningSync({ imported_count: imported }),
      ),
  });
  await openGames();
  await screen.findByText("Importing... 0 games so far.");
  const readings = [statuses()];

  for (const count of [3, 5, 7]) {
    imported = count;
    await advance(3000);
    await screen.findByText(`Importing... ${count} games so far.`);
    readings.push(statuses());
  }
  imported = 9;
  await advance(3000);
  await screen.findByText("Imported your newest 9 games.");
  readings.push(statuses());

  expect(readings).toEqual([
    ["Importing your games."],
    ["Importing your games."],
    ["Importing your games."],
    ["Importing your games."],
    ["Import finished: 9 games imported."],
  ]);
  const visible = screen.getByText("Imported your newest 9 games.");
  expect(
    visible.closest("[aria-live], [role=status], [role=alert]"),
  ).toBeNull();
});

test("a sync that was done before the page opened announces nothing", async () => {
  gamesBackend({
    "GET /syncs/latest": () =>
      reply(aSync({ status: "done", imported_count: 9 })),
  });
  await openGames();

  expect(statuses()).toEqual([]);
});

test("announces when reviews start and when they all end, not every poll", async () => {
  const game = aGame(REVIEWING);
  let current = [game, aGame({ ...REVIEWING, played_at: day(2) })];
  gamesBackend({ "GET /games": () => page(current) });
  await openGames();
  const readings = [statuses()];

  await advance(3000);
  readings.push(statuses());
  current = [
    { ...current[0], analysis_status: "done", counts: MISTAKES },
    current[1],
  ];
  await advance(3000);
  await inList().findByText(lineText("2 mistakes, 1 blunder"));
  readings.push(statuses());
  current = current.map((row) => ({
    ...row,
    analysis_status: "done",
    counts: MISTAKES,
  }));
  await advance(3000);
  await waitFor(() => expect(screen.queryByText("Reviewing…")).toBeNull());
  readings.push(statuses());

  expect(readings).toEqual([
    ["Reviewing your games."],
    ["Reviewing your games."],
    ["Reviewing your games."],
    ["Reviews finished."],
  ]);
});

const API_READS_PER_MINUTE = 120;
const SYNC_AND_LIST_PER_MINUTE = 2 * (60_000 / POLL_MS);

test("a tab with a sync running and a review reads no more than a sync and one page polled every 3 seconds, so two tabs stay well under the API limit", async () => {
  const server = gamesBackend({
    "GET /syncs/latest": () => reply(runningSync()),
    "GET /games": pagesWithReviewsOnTheFirst(6),
  });
  await openGames("/games?page=6");
  const reads = () =>
    server.count("GET /syncs/latest") + server.count("GET /games");
  const before = reads();

  await advance(60_000);

  expect(reads() - before).toBeGreaterThan(SYNC_AND_LIST_PER_MINUTE / 2);
  expect(reads() - before).toBeLessThanOrEqual(SYNC_AND_LIST_PER_MINUTE);
  expect(2 * SYNC_AND_LIST_PER_MINUTE).toBeLessThanOrEqual(
    (API_READS_PER_MINUTE * 2) / 3,
  );
});

test("games that arrive while this tab's own sync runs and a review is polled shift the page shown, which stays the true page", async () => {
  const rows = [1, 2, 3, 4, 5].map((n) =>
    aGame({ played_at: day(n), ...(n === 5 ? REVIEWING : {}) }),
  );
  const db = gameDatabase(rows, 2);
  gamesBackend({
    "GET /syncs/latest": () => reply(runningSync({ imported_count: 1 })),
    "GET /games": db.handler,
  });
  await openGames("/games?page=2");
  const arrived = aGame({ played_at: day(9) });
  db.add(arrived);

  await advance(6000);

  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  expect(shownIds()).not.toContain(arrived.id);
  expect(new Set(shownIds()).size).toBe(2);
});
