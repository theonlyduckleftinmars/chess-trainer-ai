import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { POLL_MS } from "@/lib/polling";
import { failure, reply } from "@/test/fakeServer";
import { click } from "@/test/helpers";
import {
  aGameWithoutReview,
  aReviewedGame,
  callsTo,
  openReview,
  renderReview,
  REVIEWED_ID,
  REVIEWED_TITLE,
  reviewBackend,
} from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";
import { lineText } from "@/test/lineText";

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
});

const GET = `GET /games/${REVIEWED_ID}`;
const FIRST_MISTAKE = "Your next move, Nd5, was an inaccuracy.";

function advance(ms: number) {
  return act(() => vi.advanceTimersByTimeAsync(ms));
}

function boardLabel() {
  return screen
    .getByRole("img", { name: /^Chess board\./ })
    .getAttribute("aria-label");
}

function statuses() {
  return screen
    .getAllByRole("status")
    .filter((node) => !node.id.startsWith("DndLiveRegion"))
    .map((node) => node.textContent)
    .filter(Boolean);
}

test("polls every 3 seconds while the review runs, shows the review when it is done, and stops", async () => {
  let answer: unknown = aGameWithoutReview({ analysis_status: "queued" });
  const server = reviewBackend(undefined, { [GET]: () => reply(answer) });
  await openReview();
  screen.getByText("Waiting for review");
  expect(statuses()).toContain("Reviewing this game.");
  expect(callsTo(server, GET)).toHaveLength(1);

  answer = aGameWithoutReview({ analysis_status: "running" });
  await advance(3000);
  await waitFor(() => expect(callsTo(server, GET)).toHaveLength(2));
  screen.getByText("Reviewing… this takes a minute or two");
  expect(screen.queryByRole("region", { name: /^Your mistakes/ })).toBeNull();

  answer = reviewedGame;
  await advance(3000);

  await screen.findByRole("region", { name: "Your mistakes (5)" });
  expect(screen.queryByText(/^Reviewing\.\.\./)).toBeNull();
  expect(
    screen.getByRole("img", { name: /^Your winning chances/ }),
  ).toBeDefined();
  expect(
    screen.getByText(lineText("Judged against your goal of 1700")),
  ).toBeDefined();
  expect(boardLabel()).toContain(FIRST_MISTAKE);
  expect(statuses()).toContain("Review finished.");
  expect(statuses()).not.toContain("Reviewing this game.");
  expect(callsTo(server, GET)).toHaveLength(3);

  await advance(30_000);
  expect(callsTo(server, GET)).toHaveLength(3);
});

test("a review that keeps running is the only thing polled, once every 3 seconds, so the page stays within one page's share of the API's read limit", async () => {
  const server = reviewBackend(undefined, {
    [GET]: () => reply(aGameWithoutReview({ analysis_status: "running" })),
  });
  await openReview();
  const before = server.calls.length;

  await advance(60_000);

  const reads = server.calls.slice(before);
  expect(reads.every((call) => call.key === GET)).toBe(true);
  expect(reads.length).toBeLessThanOrEqual(60_000 / POLL_MS);
  expect(reads.length).toBeGreaterThan(60_000 / POLL_MS / 2);
});

test("a position the player picked while the review ran stays when the review arrives", async () => {
  let answer: unknown = aGameWithoutReview({ analysis_status: "running" });
  reviewBackend(undefined, { [GET]: () => reply(answer) });
  await openReview();
  expect(boardLabel()).toBe("Chess board. After move 1: you played e4.");
  click("Nf3");

  answer = reviewedGame;
  await advance(3000);

  await screen.findByRole("region", { name: "Your mistakes (5)" });
  expect(boardLabel()).toBe("Chess board. After move 2: you played Nf3.");
  expect(screen.getByText("0 of 5")).toBeDefined();
});

test("a review that fails while the page is open shows the failure and Try again", async () => {
  let answer: unknown = aGameWithoutReview({ analysis_status: "running" });
  reviewBackend(undefined, { [GET]: () => reply(answer) });
  await openReview();

  answer = aGameWithoutReview({
    analysis_status: "failed",
    analysis_error: "position_timed_out",
  });
  await advance(3000);

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Review failed. One position took too long to review. Try again.",
  );
  expect(screen.getByRole("button", { name: "Try again" })).toBeDefined();
  expect(screen.getByRole("img", { name: /^Chess board\./ })).toBeDefined();
});

test("a review started on the page is followed until it is done", async () => {
  let status = "none";
  const server = reviewBackend(aGameWithoutReview(), {
    [GET]: () =>
      reply(
        status === "done"
          ? reviewedGame
          : aGameWithoutReview({ analysis_status: status as "none" }),
      ),
    [`POST /games/${REVIEWED_ID}/analysis`]: () => {
      status = "running";
      return reply({ id: REVIEWED_ID, analysis_status: "queued" }, 202);
    },
  });
  await openReview();

  click("Review this game");
  await screen.findByText("Waiting for review");
  status = "done";
  await advance(3000);

  await screen.findByRole("region", { name: "Your mistakes (5)" });
  expect(callsTo(server, GET).length).toBeGreaterThanOrEqual(2);
});

test.each([
  ["Review this game", aGameWithoutReview()],
  [
    "Try again",
    aGameWithoutReview({
      analysis_status: "failed",
      analysis_error: "engine_failed",
    }),
  ],
])(
  "a reread asked before %s was pressed does not undo it, and the page is polled",
  async (button, game) => {
    let release = () => {};
    const old = new Promise<void>((resolve) => (release = resolve));
    let reads = 0;
    let status = game.analysis_status;
    const server = reviewBackend(game, {
      [GET]: async () => {
        reads += 1;
        if (reads !== 2) return reply({ ...game, analysis_status: status });
        await old;
        return reply(game);
      },
      [`POST /games/${REVIEWED_ID}/analysis`]: () => {
        status = "queued";
        return reply({ id: REVIEWED_ID, analysis_status: "queued" }, 202);
      },
    });
    await openReview();
    act(() => focusManager.setFocused(false));
    act(() => focusManager.setFocused(true));
    await waitFor(() => expect(callsTo(server, GET)).toHaveLength(2));
    click(button);
    await screen.findByText("Waiting for review");

    release();
    await advance(100);

    expect(screen.getByText("Waiting for review")).toBeDefined();
    await advance(3000);
    expect(callsTo(server, GET)).toHaveLength(3);
  },
);

test("polling pauses in a hidden tab and fetches once when the tab is shown again", async () => {
  const server = reviewBackend(undefined, {
    [GET]: () => reply(aGameWithoutReview({ analysis_status: "running" })),
  });
  await openReview();
  expect(callsTo(server, GET)).toHaveLength(1);

  act(() => focusManager.setFocused(false));
  await advance(15_000);
  expect(callsTo(server, GET)).toHaveLength(1);

  act(() => focusManager.setFocused(true));
  await waitFor(() => expect(callsTo(server, GET)).toHaveLength(2));
  await advance(100);
  expect(callsTo(server, GET)).toHaveLength(2);
  await advance(3000);
  expect(callsTo(server, GET)).toHaveLength(3);
});

test("gives up after three failed polls in a row, keeps the page, and polls again after Try again", async () => {
  let up = true;
  const server = reviewBackend(undefined, {
    [GET]: () =>
      up
        ? reply(aGameWithoutReview({ analysis_status: "running" }))
        : failure(503, "service_unavailable", "req-poll"),
  });
  await openReview();
  up = false;

  await advance(3000);
  await advance(3000);
  await advance(3000);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The service is unavailable.");
  expect(alert.textContent).toContain("Request ID: req-poll");
  expect(callsTo(server, GET)).toHaveLength(4);
  expect(screen.getByRole("img", { name: /^Chess board\./ })).toBeDefined();
  await advance(30_000);
  expect(callsTo(server, GET)).toHaveLength(4);

  up = true;
  click("Try again");

  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(callsTo(server, GET)).toHaveLength(5);
  await advance(3000);
  expect(callsTo(server, GET)).toHaveLength(6);
});

test("a game that cannot be loaded says what to do after three tries, and Try again loads it", async () => {
  let up = false;
  const server = reviewBackend(undefined, {
    [GET]: () =>
      up
        ? reply(reviewedGame)
        : failure(503, "service_unavailable", "req-game"),
  });
  await renderReview();
  await advance(3000);
  await advance(3000);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The service is unavailable.");
  expect(alert.textContent).toContain("Request ID: req-game");
  expect(
    screen.getByRole("heading", { level: 1, name: "Game review" }),
  ).toBeDefined();
  expect(
    within(screen.getByRole("main")).getByRole("link", { name: "Games" }),
  ).toBeDefined();
  expect(callsTo(server, GET)).toHaveLength(3);
  up = true;

  click("Try again");

  await screen.findByRole("heading", { level: 1, name: REVIEWED_TITLE });
  expect(callsTo(server, GET)).toHaveLength(4);
});

test("a goal changed in the settings of another tab shows the new judgement when the tab is shown again", async () => {
  const lowerGoal = aReviewedGame({
    goal: { ...reviewedGame.goal!, goal_rating: 1000 },
    counts: { inaccuracy: 0, mistake: 1, blunder: 1 },
    flagged: [reviewedGame.flagged[1], reviewedGame.flagged[4]],
  });
  let answer = reviewedGame;
  const server = reviewBackend(undefined, { [GET]: () => reply(answer) });
  await openReview();
  expect(
    screen.getByText(lineText("Judged against your goal of 1700")),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Your mistakes (5)" }),
  ).toBeDefined();

  act(() => focusManager.setFocused(false));
  answer = lowerGoal;
  act(() => focusManager.setFocused(true));

  await screen.findByText(lineText("Judged against your goal of 1000"));
  expect(
    screen.getByRole("heading", { name: "Your mistakes (2)" }),
  ).toBeDefined();
  expect(screen.getByText("Move 8: you played c4")).toBeDefined();
  expect(screen.getByText("1 of 2")).toBeDefined();
  expect(
    screen.getByRole("img", {
      name: /Mistake at move 8 and blunder at move 15\.$/,
    }),
  ).toBeDefined();
  expect(callsTo(server, GET)).toHaveLength(2);
});

test("a goal removed in another tab changes the line to ask for a goal", async () => {
  let answer = reviewedGame;
  reviewBackend(undefined, { [GET]: () => reply(answer) });
  await openReview();

  act(() => focusManager.setFocused(false));
  answer = { ...reviewedGame, goal: null };
  act(() => focusManager.setFocused(true));

  await screen.findByText(/^No goal set for chess\.com Blitz\./);
  expect(screen.queryByText(/^Judged against/)).toBeNull();
  expect(
    within(screen.getByRole("main")).getByRole("link", { name: "Set a goal" }),
  ).toBeDefined();
});
