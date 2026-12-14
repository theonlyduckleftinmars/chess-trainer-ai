import { act, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { APP_NAME } from "@/lib/appName";
import { progressWith, unlocking } from "@/test/boardVisionProgress";
import { getQueryClient, renderAt, session } from "@/test/helpers";
import { type Progress } from "./mastery";
import { RESULT_KEY, type SessionResult } from "./session/result";

const result: SessionResult = {
  session: "fw",
  early: false,
  right: 17,
  answered: 20,
  title: "Find the square, White's side",
  up: {
    mastered: ["b3", "h6"],
    known: ["a6", "c4", "d6"],
    learning: ["a7", "g8"],
  },
  review: ["b5", "f7"],
  nextLine: "Tomorrow, 6 squares due.",
  why: "Mastery needs a second day. A square you got to known today can be mastered tomorrow at the earliest.",
};

async function showing(
  shown: Partial<SessionResult> = {},
  progress: Progress = unlocking(shown.session ?? "fw"),
) {
  await renderAt("/board-vision/done", session, progress);
  act(() => {
    getQueryClient().setQueryData(RESULT_KEY, { ...result, ...shown });
  });
  await waitFor(() => {
    expect(screen.queryByText(/no finished session/)).toBeNull();
  });
}

const card = (name: string) => screen.getByRole("region", { name });

test("the end view says how many were right, then that the session is done, with the focus on its heading", async () => {
  await showing();

  const heading = screen.getByRole("heading", { level: 1 });
  expect(heading.textContent).toBe("Session done.");
  expect(document.activeElement).toBe(heading);
  expect(document.title).toBe(`Session done | ${APP_NAME}`);
  expect(
    screen.getByText("Find the square, White's side. 17 of 20 right."),
  ).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Board vision" }).getAttribute("href"),
  ).toBe("/board-vision");
});

test.each([
  [{ early: true }, "Session ended."],
  [{ session: "check" as const }, "Check done."],
  [{ session: "mix" as const }, "Session done."],
])("the heading for %o is %s", async (shown, heading) => {
  await showing(shown);

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(heading);
});

test("what moved up groups the squares under a glyph, a name and a count, in mono", async () => {
  await showing();

  const rows = within(card("What moved up")).getAllByRole("listitem");
  expect(rows.map((row) => row.textContent)).toEqual([
    "Mastered2b3, h6",
    "Now known3a6, c4, d6",
    "Now learning2a7, g8",
  ]);
  expect(within(rows[0]!).getByText("b3, h6").className).toContain("font-mono");
});

test("a group with nothing in it is left out, and no movement says so", async () => {
  await showing({ up: { mastered: [], known: ["a6"], learning: [] } });
  expect(within(card("What moved up")).getAllByRole("listitem")).toHaveLength(
    1,
  );
  expect(screen.queryByText("Mastered")).toBeNull();
});

test("when nothing moved up it says what moves a square up", async () => {
  await showing({ up: { mastered: [], known: [], learning: [] } });

  expect(
    within(card("What moved up")).getByText(
      "Nothing moved up this time. Quick right answers move a square up.",
    ),
  ).toBeDefined();
  expect(within(card("What moved up")).queryByRole("list")).toBeNull();
});

test("needs review lists the missed squares with a count and when they come back", async () => {
  await showing();

  const review = card("Needs review");
  expect(within(review).getByText("2 squares")).toBeDefined();
  expect(within(review).getByText("b5, f7").className).toContain("font-mono");
  expect(
    within(review).getByText(
      "Missed ones come back sooner, starting with your next session.",
    ),
  ).toBeDefined();
});

test("one missed square is counted as one square", async () => {
  await showing({ review: ["b5"] });

  expect(within(card("Needs review")).getByText("1 square")).toBeDefined();
});

test("with nothing missed it says every answer was right and shows no count", async () => {
  await showing({ review: [] });

  const review = card("Needs review");
  expect(
    within(review).getByText("Nothing missed. Every answer was right."),
  ).toBeDefined();
  expect(within(review).queryByText(/squares?$/)).toBeNull();
});

test.each(["check", "mix"] as const)(
  "after a %s the card is Back into practice, and says they return to their step",
  async (kind) => {
    await showing({
      session: kind,
      title: "Practice",
      review: ["c4 (Find, White's side)"],
    });

    const review = card("Back into practice");
    expect(
      within(review).getByText(
        "They go back into their step until you master them again.",
      ),
    ).toBeDefined();
    expect(within(review).getByText("c4 (Find, White's side)")).toBeDefined();
    expect(screen.queryByRole("region", { name: "Needs review" })).toBeNull();
  },
);

test("the next session card says what is due tomorrow and why it takes a second day", async () => {
  await showing();

  const next = card("Next session");
  expect(within(next).getByText("Tomorrow, 6 squares due.")).toBeDefined();
  expect(
    within(next).getByText(
      "Mastery needs a second day. A square you got to known today can be mastered tomorrow at the earliest.",
    ),
  ).toBeDefined();
});

test("a mastered step says what opens next and gives no second-day sentence", async () => {
  await showing({
    nextLine: "Step mastered. Next: Name the square, White's side.",
    why: "",
  });

  const next = card("Next session");
  expect(
    within(next).getByText(
      "Step mastered. Next: Name the square, White's side.",
    ),
  ).toBeDefined();
  expect(next.querySelectorAll("p")).toHaveLength(1);
});

test("the actions are Back to Board vision, then Another session for the same step", async () => {
  await showing({ session: "nb" });

  expect(
    screen
      .getByRole("link", { name: "Back to Board vision" })
      .getAttribute("href"),
  ).toBe("/board-vision");
  expect(
    screen.getByRole("link", { name: "Another session" }).getAttribute("href"),
  ).toBe("/board-vision/session/nb");
});

test("another session after a check is a practice, not a second check", async () => {
  await showing({ session: "check" });

  expect(
    screen.getByRole("link", { name: "Another session" }).getAttribute("href"),
  ).toBe("/board-vision/session/mix");
});

test.each(["check", "mix"] as const)(
  "after a %s with a miss, another session is the step that needs the work, never a locked practice",
  async (kind) => {
    await showing({ session: kind }, unlocking("play"));

    expect(
      screen
        .getByRole("link", { name: "Another session" })
        .getAttribute("href"),
    ).toBe("/board-vision/session/play");
  },
);

test("after a miss in the first step, another session is the first step", async () => {
  await showing({ session: "mix" }, progressWith({}));

  expect(
    screen.getByRole("link", { name: "Another session" }).getAttribute("href"),
  ).toBe("/board-vision/session/fw");
});

test("after a mix with nothing missed, another session is another practice", async () => {
  await showing({ session: "mix" }, unlocking("mix"));

  expect(
    screen.getByRole("link", { name: "Another session" }).getAttribute("href"),
  ).toBe("/board-vision/session/mix");
});

test("it says saving is coming soon, and never that progress was saved", async () => {
  await showing();

  expect(screen.getByText("Saving progress is coming soon.")).toBeDefined();
  expect(document.body.textContent).not.toMatch(/saved to your account/i);
});

test("with no session to show, the page says so and leads back", async () => {
  await renderAt("/board-vision/done", session);

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Session done",
  );
  expect(
    screen.getByText(
      "There is no finished session to show here. Start one from Board vision.",
    ),
  ).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Back to Board vision" })
      .getAttribute("href"),
  ).toBe("/board-vision");
});
