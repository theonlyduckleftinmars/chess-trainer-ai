import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { APP_NAME } from "@/lib/appName";
import { failure, reply } from "@/test/fakeServer";
import {
  aBatch,
  aBlackPuzzle,
  aPuzzle,
  askedFor,
  openPuzzles,
  puzzlesBackend,
} from "@/test/puzzlesServer";

const none = (overrides: Record<string, unknown> = {}) =>
  aBatch([], { due: 0, new: 0, ...overrides });

test("shows the first puzzle of the batch, with its facts, the task, where it came from and the counts", async () => {
  puzzlesBackend();
  await openPuzzles();

  expect(
    screen.getByRole("heading", { level: 1, name: "Practice puzzles" }),
  ).toBeDefined();
  expect(document.title).toBe(`Practice puzzles | ${APP_NAME}`);
  expect(
    screen.getByRole("heading", { level: 2, name: "Puzzle 1 of 2" }),
  ).toBeDefined();
  const facts = within(screen.getByRole("list", { name: "About this puzzle" }));
  expect(
    facts.getAllByRole("listitem").map((item) => item.textContent),
  ).toEqual(["??Blunder in your game", "Opening", "New puzzle"]);
  expect(
    screen.getByRole("heading", {
      level: 2,
      name: "White to play. Find a better move.",
    }),
  ).toBeDefined();
  expect(
    screen.getByText("From your blitz game on Lichess, Dec 3."),
  ).toBeDefined();
  expect(
    screen.getByText("1 to repeat, 2 new. From your 37 newest reviewed games."),
  ).toBeDefined();
});

test("a puzzle that is back to repeat says so, and the task names the side to play", async () => {
  puzzlesBackend({
    "GET /puzzles": () =>
      reply(aBatch([aBlackPuzzle({ repeat: true })], { due: 1, new: 0 })),
  });
  await openPuzzles();

  expect(screen.getByText("To repeat")).toBeDefined();
  expect(
    screen.getByRole("heading", {
      level: 2,
      name: "Black to play. Find a better move.",
    }),
  ).toBeDefined();
});

test("the filters are one closed disclosure that names both current values in the options' own words, and the app never opens it", async () => {
  puzzlesBackend();
  await openPuzzles("/puzzles?type=missed_mate&phase=endgame");

  expect(filtersSummary().textContent).toBe(
    "Filters: Missed a checkmate, Endgame",
  );
  expect(filtersDetails().open).toBe(false);
  for (const label of ["What went wrong", "Phase of the game"]) {
    expect(filtersDetails().contains(screen.getByLabelText(label))).toBe(true);
  }
});

test("with no filter chosen, the summary says Anything and Any phase", async () => {
  puzzlesBackend();
  await openPuzzles();

  expect(filtersSummary().textContent).toBe("Filters: Anything, Any phase");
});

test("the count line comes after the puzzle's Hint and Show the answer buttons", async () => {
  puzzlesBackend();
  await openPuzzles();

  const show = screen.getByRole("button", { name: "Show the answer" });
  const count = screen.getByText(
    "1 to repeat, 2 new. From your 37 newest reviewed games.",
  );

  expect(
    show.compareDocumentPosition(count) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
});

test("the page keeps the focus on its own heading when it opens", async () => {
  puzzlesBackend();
  await openPuzzles();

  expect(document.activeElement).toBe(
    screen.getByRole("heading", { level: 1, name: "Practice puzzles" }),
  );
});

test("the board's label and caption name neither the game's move nor the better move", async () => {
  puzzlesBackend();
  await openPuzzles();

  const label = screen
    .getByRole("img", { name: /^Chess board\./ })
    .getAttribute("aria-label");
  const caption = document.querySelector("p[aria-hidden='true']")?.textContent;

  expect(label).toBe("Chess board. White to move after Bc5.");
  expect(caption).toBe("White to move after Bc5.");
  for (const hidden of ["Nxe5", "d3", "d2d3", "f3e5"]) {
    expect(label).not.toContain(hidden);
    expect(caption).not.toContain(hidden);
  }
});

test("a page of one reviewed game says so in the singular", async () => {
  puzzlesBackend({
    "GET /puzzles": () => reply(aBatch([aPuzzle()], { games: 1 })),
  });
  await openPuzzles();

  expect(screen.getByText(/From your newest reviewed game\.$/)).toBeDefined();
});

test("a position that is not a position is a failure, and no board is built from it", async () => {
  puzzlesBackend({
    "GET /puzzles": () => reply(aBatch([aPuzzle({ fen: "not a fen" })])),
  });
  await openPuzzles();

  expect(await screen.findByRole("alert")).toBeDefined();
  expect(screen.queryByRole("combobox", { name: "Your move" })).toBeNull();
  expect(screen.getByRole("button", { name: "Try again" })).toBeDefined();
});

test("with no reviewed games, the page says to review one and links to the games", async () => {
  puzzlesBackend({ "GET /puzzles": () => reply(none({ games: 0 })) });
  await openPuzzles();

  expect(
    screen.getByRole("heading", { level: 2, name: "No reviewed games yet" }),
  ).toBeDefined();
  expect(screen.getByText(/Review a game first\./)).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Go to your games" }).getAttribute("href"),
  ).toBe("/games");
});

test("with games but nothing flagged, the page says why and names the goals where inaccuracies start", async () => {
  puzzlesBackend({ "GET /puzzles": () => reply(none()) });
  await openPuzzles();

  expect(
    screen.getByRole("heading", { level: 2, name: "No puzzles yet" }),
  ).toBeDefined();
  expect(
    screen.getByText(/None of your moves in your 37 newest reviewed games/),
  ).toBeDefined();
  expect(screen.getByText(/1600 and up on chess\.com/)).toBeDefined();
  expect(screen.getByText(/1800 and up on Lichess/)).toBeDefined();
});

test("with a filter that matches nothing, the page says so", async () => {
  puzzlesBackend({ "GET /puzzles": () => reply(none()) });
  await openPuzzles("/puzzles?type=missed_mate");

  expect(
    screen.getByRole("heading", {
      level: 2,
      name: "No puzzles match these filters",
    }),
  ).toBeDefined();
});

test("when every puzzle is done, the page says when the next one comes back", async () => {
  puzzlesBackend({
    "GET /puzzles": () => reply(none({ next_due_at: "2026-12-12T12:00:00Z" })),
  });
  await openPuzzles();

  expect(
    screen.getByRole("heading", { level: 2, name: "You're done for now" }),
  ).toBeDefined();
  expect(
    screen.getByText("Your next puzzle comes back on Dec 12."),
  ).toBeDefined();
});

const filtersSummary = () => screen.getByText(/^Filters:/);
const filtersDetails = () =>
  filtersSummary().closest("details") as HTMLDetailsElement;

test("a filter in the address is asked for, and a bad value in it is dropped", async () => {
  const server = puzzlesBackend();
  await openPuzzles("/puzzles?type=nonsense&phase=endgame");
  fireEvent.click(filtersSummary());

  expect(askedFor(server)).toEqual([{ phase: "endgame" }]);
  expect(filtersSummary().textContent).toBe("Filters: Anything, Endgame");
  expect(
    (screen.getByLabelText("Phase of the game") as HTMLSelectElement).value,
  ).toBe("endgame");
});

test("choosing a filter asks again with it and replaces the address, keeping focus on the filter", async () => {
  const server = puzzlesBackend();
  const router = await openPuzzles();
  const before = window.history.length;
  fireEvent.click(filtersSummary());
  const filter = screen.getByLabelText("What went wrong");
  filter.focus();

  fireEvent.change(filter, { target: { value: "left_piece" } });

  await waitFor(() => expect(askedFor(server)).toHaveLength(2));
  expect(askedFor(server)[1]).toEqual({ type: "left_piece" });
  expect(filtersSummary().textContent).toBe(
    "Filters: Left a piece to be taken, Any phase",
  );
  expect(filtersDetails().open).toBe(true);
  expect(router.state.location.search).toEqual({ type: "left_piece" });
  expect(window.history.length).toBe(before);
  await screen.findByRole("heading", { level: 2, name: "Puzzle 1 of 2" });
  expect(document.activeElement).toBe(filter);

  fireEvent.change(filter, { target: { value: "" } });
  await waitFor(() => expect(askedFor(server)).toHaveLength(3));
  expect(askedFor(server)[2]).toEqual({});
});

test.each([
  [
    "a 429",
    () => failure(429, "rate_limited"),
    "You've asked for this too often. Try again in a minute.",
    false,
  ],
  [
    "a 503",
    () => failure(503, "service_unavailable"),
    "The service is unavailable. Try again in a minute.",
    true,
  ],
  [
    "a network error",
    () => {
      throw new TypeError("no network");
    },
    "We couldn't reach the server. Check your connection and try again.",
    true,
  ],
])(
  "%s on the read shows its message, and a retry only when it can help",
  async (_, handler, message, retry) => {
    const server = puzzlesBackend({ "GET /puzzles": handler });
    await openPuzzles();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(message)).toBeDefined();
    expect(!!within(alert).queryByRole("button", { name: "Try again" })).toBe(
      retry,
    );
    expect(askedFor(server)).toHaveLength(1);
  },
);

test("a retry after a failure asks again and shows the puzzles", async () => {
  let asked = 0;
  puzzlesBackend({
    "GET /puzzles": () =>
      asked++ === 0 ? failure(503, "service_unavailable") : reply(aBatch()),
  });
  await openPuzzles();

  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));

  expect(
    await screen.findByRole("heading", { level: 2, name: "Puzzle 1 of 2" }),
  ).toBeDefined();
});

test("a retry after a first failure keeps focus on a heading while it loads, and on the first puzzle after", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let asked = 0;
  puzzlesBackend({
    "GET /puzzles": async () => {
      if (asked++ === 0) return failure(503, "service_unavailable");
      await held;
      return reply(aBatch());
    },
  });
  await openPuzzles();
  const retry = await screen.findByRole("button", { name: "Try again" });
  retry.focus();

  fireEvent.click(retry);

  const loading = await screen.findByRole("heading", {
    level: 2,
    name: "Loading your next puzzles...",
  });
  expect(document.activeElement).toBe(loading);
  release();
  const first = await screen.findByRole("heading", {
    level: 2,
    name: "Puzzle 1 of 2",
  });
  await waitFor(() => expect(document.activeElement).toBe(first));
});

test("a retry that fails again puts focus on the failure heading", async () => {
  puzzlesBackend({ "GET /puzzles": () => failure(503, "service_unavailable") });
  await openPuzzles();
  const retry = await screen.findByRole("button", { name: "Try again" });
  retry.focus();

  fireEvent.click(retry);

  const heading = await screen.findByRole("heading", {
    level: 2,
    name: "We couldn't load your puzzles",
  });
  await waitFor(() => expect(document.activeElement).toBe(heading));
  expect(document.activeElement).not.toBe(document.body);
});

test("another tab or window coming back does not read the batch again", async () => {
  const server = puzzlesBackend();
  await openPuzzles();

  window.dispatchEvent(new Event("focus"));
  document.dispatchEvent(new Event("visibilitychange"));
  await new Promise((done) => setTimeout(done, 50));

  expect(askedFor(server)).toHaveLength(1);
});
