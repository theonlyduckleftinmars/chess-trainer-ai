import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { aGame, aSync, failure, page, reply } from "@/test/fakeServer";
import { gamesBackend, openGames } from "@/test/gamesServer";
import { click } from "@/test/helpers";
import { lineText } from "@/test/lineText";

afterEach(() => {
  vi.useRealTimers();
});

function rows() {
  return within(screen.getByRole("region", { name: "Games" })).getAllByRole(
    "listitem",
  );
}

const MISTAKES = { inaccuracy: 0, mistake: 2, blunder: 1 };
const LIMIT_LINE =
  "You've reached today's review limit. Reviews start again tomorrow (UTC).";

function announced() {
  return screen
    .getAllByRole("status")
    .map((node) => node.textContent)
    .filter((text) => text === LIMIT_LINE);
}

function rowOf(name: RegExp) {
  const row = screen.getByRole("link", { name }).closest("li");
  if (!row) throw new Error("no row");
  return row;
}

test("a row says who won, with which color, the time control, both ratings and the date", async () => {
  const game = aGame({
    result: "loss",
    user_color: "black",
    time_class: "blitz",
    user_rating: 846,
    opponent_rating: 901,
    played_at: "2020-12-06T12:00:00Z",
  });
  gamesBackend({ "GET /games": () => page([game]) });
  await openGames();

  const link = screen.getByRole("link", {
    name: "Lost as Black, Blitz, 846 vs 901, Dec 6, 2020",
  });
  expect(link.getAttribute("href")).toBe(`/games/${game.id}`);
});

test.each([
  [{ analysis_status: "none" }, "Not reviewed", "Review"],
  [{ analysis_status: "queued" }, "Waiting for review", null],
  [{ analysis_status: "running" }, "Reviewing…", null],
  [
    { analysis_status: "done", counts: MISTAKES },
    "2 mistakes, 1 blunder",
    null,
  ],
  [
    {
      analysis_status: "done",
      counts: { inaccuracy: 4, mistake: 0, blunder: 0 },
    },
    "4 inaccuracies",
    null,
  ],
  [
    {
      analysis_status: "done",
      counts: { inaccuracy: 0, mistake: 0, blunder: 0 },
    },
    "No mistakes",
    null,
  ],
  [{ analysis_status: "done", counts: null }, "Not reviewed", "Review"],
  [
    { analysis_status: "failed", analysis_error: "engine_failed" },
    "Review failed.",
    "Try again",
  ],
])("a game with %j reads %s", async (overrides, text, button) => {
  gamesBackend({ "GET /games": () => page([aGame(overrides)]) });
  await openGames();

  const [row] = rows();
  expect(within(row).getByText(lineText(text))).toBeDefined();
  const buttons = within(row).queryAllByRole("button");
  expect(buttons.map((b) => b.textContent)).toEqual(button ? [button] : []);
});

test.each([
  ["engine_unavailable", "The review engine isn't available right now."],
  ["engine_failed", "The review engine stopped partway."],
  ["position_timed_out", "One position took too long to review."],
  ["game_timed_out", "This game took too long to review."],
  ["analysis_timed_out", "The review took too long and was stopped."],
  ["queue_unavailable", "We couldn't start the review."],
  ["internal_error", "Something went wrong on our side."],
  [null, "Something went wrong. Check your connection"],
  ["something_new", "Something went wrong. Check your connection"],
])("a review that failed with %s says %s", async (code, text) => {
  gamesBackend({
    "GET /games": () =>
      page([aGame({ analysis_status: "failed", analysis_error: code })]),
  });
  await openGames();

  const reason = within(rows()[0]).getByText(text, { exact: false });
  expect(rows()[0].textContent).toContain("Review failed.");
  const button = screen.getByRole("button", { name: /^Try again:/ });
  expect(button.getAttribute("aria-describedby")).toBe(reason.id);
});

test("the link and the button are separate controls, each named for its game", async () => {
  const first = aGame({ time_class: "rapid" });
  const second = aGame({ time_class: "blitz", analysis_status: "failed" });
  gamesBackend({ "GET /games": () => page([first, second]) });
  await openGames();

  const row = rowOf(/Rapid/);
  const link = within(row).getByRole("link");
  const button = within(row).getByRole("button");
  expect(link.contains(button)).toBe(false);
  expect(button.closest("a")).toBeNull();
  expect(button.getAttribute("aria-label")).toBe(
    "Review: Won as White, Rapid, 850 vs 872, Dec 7",
  );
  expect(
    screen
      .getByRole("button", { name: /^Try again:/ })
      .getAttribute("aria-label"),
  ).toBe("Try again: Won as White, Blitz, 850 vs 872, Dec 7");
});

test("following a row's link opens that game", async () => {
  const game = aGame();
  gamesBackend({ "GET /games": () => page([game]) });
  const router = await openGames();

  fireEvent.click(screen.getByRole("link", { name: /^Won as White/ }));

  await screen.findByRole("heading", { level: 1, name: "Game review" });
  expect(router.state.location.pathname).toBe(`/games/${game.id}`);
});

test("pressing Review queues the review without following the link, and the row waits", async () => {
  const game = aGame();
  let queued = false;
  const server = gamesBackend({
    "GET /games": () =>
      page([queued ? { ...game, analysis_status: "queued" } : game]),
    [`POST /games/${game.id}/analysis`]: () => {
      queued = true;
      return reply({ id: game.id, analysis_status: "queued" }, 202);
    },
  });
  const router = await openGames();
  const [row] = rows();

  click(`Review: Won as White, Rapid, 850 vs 872, Dec 7`);

  await within(row).findByText("Waiting for review");
  expect(router.state.location.pathname).toBe("/games");
  expect(within(row).queryByRole("button")).toBeNull();
  expect(server.count(`POST /games/${game.id}/analysis`)).toBe(1);
  expect(server.count("GET /games")).toBe(1);
  expect(document.activeElement).toBe(within(row).getByRole("link"));
});

test("Try again on a failed review queues it again and clears the failure", async () => {
  const game = aGame({
    analysis_status: "failed",
    analysis_error: "game_timed_out",
  });
  const server = gamesBackend({
    "GET /games": () => page([game]),
    [`POST /games/${game.id}/analysis`]: () =>
      reply({ id: game.id, analysis_status: "queued" }, 202),
  });
  await openGames();

  click("Try again: Won as White, Rapid, 850 vs 872, Dec 7");

  await screen.findByText("Waiting for review");
  expect(screen.queryByText(/Review failed/)).toBeNull();
  expect(server.count(`POST /games/${game.id}/analysis`)).toBe(1);
});

test("a review button cannot be pressed twice while its request is out", async () => {
  const game = aGame();
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const server = gamesBackend({
    "GET /games": () => page([game]),
    [`POST /games/${game.id}/analysis`]: async () => {
      await held;
      return reply({ id: game.id, analysis_status: "queued" }, 202);
    },
  });
  await openGames();
  const button = screen.getByRole("button", { name: /^Review:/ });

  fireEvent.click(button);
  await waitFor(() =>
    expect((button as HTMLButtonElement).disabled).toBe(true),
  );
  fireEvent.click(button);
  release();

  await screen.findByText("Waiting for review");
  expect(server.count(`POST /games/${game.id}/analysis`)).toBe(1);
});

test("only the review button that was pressed is busy while its request is out", async () => {
  const first = aGame({ time_class: "rapid" });
  const second = aGame({ time_class: "blitz" });
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  gamesBackend({
    "GET /games": () => page([first, second]),
    [`POST /games/${first.id}/analysis`]: async () => {
      await held;
      return reply({ id: first.id, analysis_status: "queued" }, 202);
    },
  });
  await openGames();
  const [pressed, other] = screen.getAllByRole("button", { name: /^Review:/ });

  fireEvent.click(pressed);

  await waitFor(() => expect(pressed.getAttribute("aria-busy")).toBe("true"));
  expect(other.getAttribute("aria-busy")).toBeNull();
  release();
  await screen.findByText("Waiting for review");
  expect(document.querySelector("[aria-busy='true']")).toBeNull();
});

test.each([
  [404, "not_found", "That was already removed. Reload the page."],
  [409, "analysis_in_progress", "This game is already waiting for a review"],
  [409, "already_reviewed", "This game has already been reviewed."],
  [429, "rate_limited", "Too many requests. Wait a moment and try again."],
  [422, "invalid_request", "Check what you entered and try again."],
  [503, "service_unavailable", "The service is unavailable."],
  [500, "internal_error", "Something went wrong on our side."],
  [401, "unauthorized", "Sign in again to continue."],
  [500, "something_new", "Something went wrong. Check your connection"],
])(
  "Review refused with %i %s says %s on that row and reloads its page",
  async (status, code, text) => {
    const first = aGame({ time_class: "rapid" });
    const second = aGame({ time_class: "blitz" });
    const server = gamesBackend({
      "GET /games": () => page([first, second]),
      [`POST /games/${first.id}/analysis`]: () =>
        failure(status, code, "req-review"),
    });
    await openGames();

    click("Review: Won as White, Rapid, 850 vs 872, Dec 7");

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-review");
    expect(rowOf(/Rapid/).contains(alert)).toBe(true);
    expect(rowOf(/Blitz/).querySelector("[role=alert]")).toBeNull();
    expect(document.body.textContent).not.toContain("The server says");
    await waitFor(() => expect(server.count("GET /games")).toBe(2));
    expect(
      (
        within(rowOf(/Rapid/)).getByRole("button", {
          name: /^Review:/,
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false);
  },
);

test("a review that was already made shows its result once the page reloads", async () => {
  const game = aGame();
  let reviewed = false;
  gamesBackend({
    "GET /games": () =>
      page([
        reviewed
          ? { ...game, analysis_status: "done", counts: MISTAKES }
          : game,
      ]),
    [`POST /games/${game.id}/analysis`]: () => {
      reviewed = true;
      return failure(409, "already_reviewed");
    },
  });
  await openGames();

  click("Review: Won as White, Rapid, 850 vs 872, Dec 7");

  await within(screen.getByRole("region", { name: "Games" })).findByText(
    lineText("2 mistakes, 1 blunder"),
  );
  expect(
    screen.getByRole("region", {
      name: "Next: the 3 flagged moves in your win on Dec 7",
    }),
  ).toBeDefined();
});

test("at the daily limit every Review and Try again button is disabled and one line says when reviews start again", async () => {
  const [first, second, third] = [
    aGame({ time_class: "rapid" }),
    aGame({ time_class: "blitz" }),
    aGame({
      time_class: "bullet",
      analysis_status: "failed",
      analysis_error: "engine_failed",
    }),
  ];
  const server = gamesBackend({
    "GET /games": () => page([first, second, third]),
    [`POST /games/${first.id}/analysis`]: () =>
      failure(429, "daily_review_limit_reached", "req-limit"),
  });
  await openGames();

  click("Review: Won as White, Rapid, 850 vs 872, Dec 7");

  await waitFor(() => expect(announced()).toEqual([LIMIT_LINE]));
  expect(screen.queryByRole("alert")).toBeNull();
  for (const button of screen.getAllByRole("button", {
    name: /^(Review|Try again):/,
  })) {
    expect((button as HTMLButtonElement).disabled).toBe(true);
  }
  expect(
    screen.getAllByRole("button", { name: /^(Review|Try again):/ }),
  ).toHaveLength(3);
  expect(
    within(rowOf(/^Won as White, Rapid/)).getByText(LIMIT_LINE),
  ).toBeDefined();
  expect(
    within(rowOf(/^Won as White, Blitz/)).queryByText(LIMIT_LINE),
  ).toBeNull();
  expect(document.activeElement).toBe(
    screen.getByRole("link", { name: /^Won as White, Rapid/ }),
  );
  expect(server.count("GET /games")).toBe(1);
  expect(screen.getByRole("button", { name: "Sync chess.com" })).toBeDefined();
});

test("the daily limit ends with the UTC day", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date("2026-12-08T23:59:00Z"));
  const game = aGame();
  gamesBackend({
    "GET /games": () => page([game]),
    [`POST /games/${game.id}/analysis`]: () =>
      failure(429, "daily_review_limit_reached"),
    "POST /syncs": () => reply(aSync(), 202),
  });
  await openGames();
  click("Review: Won as White, Rapid, 850 vs 872, Dec 7");
  await waitFor(() => expect(announced()).toEqual([LIMIT_LINE]));

  vi.setSystemTime(new Date("2026-12-09T00:01:00Z"));
  click("Sync chess.com");

  await waitFor(() => expect(announced()).toEqual([]));
  expect(screen.queryByText(LIMIT_LINE)).toBeNull();
  expect(
    (screen.getByRole("button", { name: /^Review:/ }) as HTMLButtonElement)
      .disabled,
  ).toBe(false);
});

test("with no games it says so", async () => {
  gamesBackend();
  await openGames();

  expect(screen.getByText("No games yet.")).toBeDefined();
  expect(
    screen.queryByRole("navigation", { name: "Pages of your games" }),
  ).toBeNull();
});

test("a row shows the opening name under the result, and no ECO code", async () => {
  const game = aGame({
    opening: { eco: "B90", name: "Sicilian Defense: Najdorf Variation" },
  });
  gamesBackend({ "GET /games": () => page([game]) });
  await openGames();

  const name = within(rows()[0]).getByText(
    "Sicilian Defense: Najdorf Variation",
  );
  expect(name.previousElementSibling).toBe(
    screen.getByRole("link", { name: /^Won as White/ }),
  );
  expect(rows()[0].textContent).not.toContain("B90");
});

test("a game with no opening yet shows no opening line", async () => {
  gamesBackend({ "GET /games": () => page([aGame()]) });
  await openGames();

  const link = screen.getByRole("link", { name: /^Won as White/ });
  expect(link.parentElement?.querySelector("p")).toBeNull();
  expect(within(rows()[0]).getByText("Not reviewed")).toBeDefined();
});

test("each count keeps its words and gets a shape that assistive technology skips", async () => {
  const counts = { inaccuracy: 3, mistake: 1, blunder: 1 };
  gamesBackend({
    "GET /games": () => page([aGame({ analysis_status: "done", counts })]),
  });
  await openGames();

  const line = within(rows()[0]).getByText(
    lineText("3 inaccuracies, 1 mistake, 1 blunder"),
  );

  expect(line.querySelectorAll("[aria-hidden=true]")).toHaveLength(3);
});

test("the result word beside a row is hidden from assistive technology, which reads it through the link", async () => {
  gamesBackend({ "GET /games": () => page([aGame({ result: "loss" })]) });
  await openGames();

  const word = within(rows()[0]).getByText("Lost");

  expect(word.getAttribute("aria-hidden")).toBe("true");
  expect(screen.getByRole("link", { name: /^Lost as White/ })).toBeDefined();
});
