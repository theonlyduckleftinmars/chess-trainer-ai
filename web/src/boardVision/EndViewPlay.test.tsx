import { act, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { unlocking } from "@/test/boardVisionProgress";
import { getQueryClient, renderAt, session } from "@/test/helpers";
import { RESULT_KEY, type SessionResult } from "./session/result";

const result: SessionResult = {
  session: "play",
  early: false,
  right: 19,
  answered: 20,
  title: "Play the move, openings",
  up: { mastered: ["Captures", "Piece moves"], known: [], learning: [] },
  review: ["d4", "Nbd2"],
  nextLine: "Tomorrow, 3 kinds due.",
  why: "Mastery needs a second day. A kind of move you got to known today can be mastered tomorrow at the earliest.",
};

async function showing(shown: Partial<SessionResult> = {}) {
  await renderAt("/board-vision/done", session, unlocking("play"));
  act(() => {
    getQueryClient().setQueryData(RESULT_KEY, { ...result, ...shown });
  });
  await waitFor(() => {
    expect(screen.queryByText(/no finished session/)).toBeNull();
  });
}

const card = (name: string) => screen.getByRole("region", { name });

test("the end view for the openings names the session and says it is done", async () => {
  await showing();

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Session done.",
  );
  expect(
    screen.getByText("Play the move, openings. 19 of 20 right."),
  ).toBeDefined();
});

test("kinds that moved up are written in words, not in mono", async () => {
  await showing();

  const [row] = within(card("What moved up")).getAllByRole("listitem");
  expect(row!.textContent).toBe("Mastered2Captures, Piece moves");
  expect(
    within(row!).getByText("Captures, Piece moves").className,
  ).not.toContain("font-mono");
});

test("when no kind moved up it says what moves a kind of move up", async () => {
  await showing({ up: { mastered: [], known: [], learning: [] } });

  expect(
    within(card("What moved up")).getByText(
      "Nothing moved up this time. Quick right answers move a kind of move up.",
    ),
  ).toBeDefined();
});

test("the moves you missed are counted as moves and written in mono", async () => {
  await showing();

  const review = card("Needs review");
  expect(within(review).getByText("2 moves")).toBeDefined();
  expect(within(review).getByText("d4, Nbd2").className).toContain("font-mono");
  expect(
    within(review).getByText(
      "Missed ones come back sooner, starting with your next session.",
    ),
  ).toBeDefined();
});

test("one missed move is a move, not moves", async () => {
  await showing({ review: ["d4"] });

  expect(within(card("Needs review")).getByText("1 move")).toBeDefined();
});

test("the next session line and its reason are shown, and another session is another openings session", async () => {
  await showing();

  const next = card("Next session");
  expect(within(next).getByText("Tomorrow, 3 kinds due.")).toBeDefined();
  expect(
    within(next).getByText(/^Mastery needs a second day\. A kind of move/),
  ).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Another session" }).getAttribute("href"),
  ).toBe("/board-vision/session/play");
});
