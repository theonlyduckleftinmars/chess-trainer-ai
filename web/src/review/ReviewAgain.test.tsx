import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { failure, reply } from "@/test/fakeServer";
import { click } from "@/test/helpers";
import { humanLine, panel } from "@/test/reviewDom";
import {
  aGameWithoutReview,
  aReviewedGame,
  callsTo,
  openReview,
  REVIEWED_ID,
  reviewBackend,
} from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
});

const GET = `GET /games/${REVIEWED_ID}`;
const POST = `POST /games/${REVIEWED_ID}/analysis`;
const SENTENCE =
  "Review this game again to add what players near your goal would play.";
const LIMIT_LINE =
  "You've reached today's review limit. Reviews start again tomorrow (UTC).";

const outdated = aReviewedGame({ review_outdated: true, human_rating: null });

function advance(ms: number) {
  return act(() => vi.advanceTimersByTimeAsync(ms));
}

function again() {
  return screen.getByRole("button", { name: "Review again" });
}

test("offers Review again, with what it adds, beside the review that came before the line", async () => {
  reviewBackend(outdated);
  await openReview();

  expect(screen.getByText(SENTENCE)).toBeDefined();
  expect((again() as HTMLButtonElement).disabled).toBe(false);
  expect(screen.queryByRole("button", { name: "Review this game" })).toBeNull();
  expect(panel().getByText("1 of 5")).toBeDefined();
  expect(humanLine()).toBeNull();
});

test.each([
  ["a review that is up to date", aReviewedGame()],
  ["a game with no goal", aReviewedGame({ goal: null, review_outdated: true })],
  [
    "a game with no mistakes",
    aReviewedGame({ flagged: [], review_outdated: true }),
  ],
])("offers nothing for %s", async (_, game) => {
  reviewBackend(game);
  await openReview();

  expect(screen.queryByRole("button", { name: /^Review/ })).toBeNull();
  expect(screen.queryByText(SENTENCE)).toBeNull();
});

test("starts the review again, waits for it by polling, and then shows the line in place of the offer", async () => {
  const fresh = aReviewedGame({
    human_rating: 1700,
    flagged: [
      {
        ...reviewedGame.flagged[0],
        human_moves: [{ san: "O-O", uci: "e1g1", pct: 41 }],
      },
    ],
  });
  let answer: unknown = outdated;
  const server = reviewBackend(undefined, {
    [GET]: () => reply(answer),
    [POST]: () => {
      answer = aGameWithoutReview({ analysis_status: "running" });
      return reply({ id: REVIEWED_ID, analysis_status: "queued" }, 202);
    },
  });
  await openReview();

  click("Review again");

  await screen.findByText("Waiting for review");
  expect(screen.queryByRole("button", { name: "Review again" })).toBeNull();
  expect(callsTo(server, POST)).toHaveLength(1);
  await advance(3000);
  await screen.findByText("Reviewing… this takes a minute or two");
  answer = fresh;
  await advance(3000);

  await screen.findByRole("region", { name: "Your mistakes (1)" });
  expect(humanLine()?.textContent).toBe(
    "Players near your goal (1700) most often play O-O (41%).",
  );
  expect(screen.queryByRole("button", { name: "Review again" })).toBeNull();
  const reads = callsTo(server, GET).length;
  await advance(30_000);
  expect(callsTo(server, GET)).toHaveLength(reads);
});

test("says the daily limit is reached, in a quiet line, and disables the button", async () => {
  const server = reviewBackend(outdated, {
    [POST]: () => failure(429, "daily_review_limit_reached", "req-again"),
  });
  await openReview();

  click("Review again");

  await waitFor(() => expect(screen.getByText(LIMIT_LINE)).toBeDefined());
  expect((again() as HTMLButtonElement).disabled).toBe(true);
  expect(document.body.textContent).not.toContain("Request ID");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(callsTo(server, GET)).toHaveLength(1);
});

test("shows any other refusal with its request ID, keeps the button, and reads the game again", async () => {
  const server = reviewBackend(outdated, {
    [POST]: () => failure(503, "service_unavailable", "req-again"),
  });
  await openReview();

  click("Review again");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The service is unavailable.");
  expect(alert.textContent).toContain("Request ID: req-again");
  expect((again() as HTMLButtonElement).disabled).toBe(false);
  await waitFor(() => expect(callsTo(server, GET)).toHaveLength(2));
});
