import { fireEvent, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { APP_NAME } from "@/lib/appName";
import {
  allMastered,
  progressWith,
  unlocking,
} from "@/test/boardVisionProgress";
import { getQueryClient, renderAt, session } from "@/test/helpers";
import { STEP_IDS, type SessionId } from "./mastery";
import { PROGRESS_KEY } from "./useBoardVisionProgress";

const everything = () =>
  Object.fromEntries(STEP_IDS.map((id) => [id, allMastered(id)]));

const open = (step: SessionId, progress = progressWith({})) =>
  renderAt(`/board-vision/session/${step}`, session, progress);

test.each([
  ["nw", "Name the square", "step 1: Find the square, White's side"],
  ["fb", "Find the square", "step 2: Name the square, White's side"],
  ["nb", "Name the square", "step 3: Find the square, Black's side"],
  ["play", "Play the move", "step 4: Name the square, Black's side"],
  ["mix", "Practice", "step 5: Play the move, openings"],
  ["check", "2-minute check", "step 5: Play the move, openings"],
] as const)(
  "opening %s before it is open shows a calm page instead of a session",
  async (step, title, after) => {
    await open(step);

    const heading = screen.getByRole("heading", { level: 1 });
    expect(heading.textContent).toBe(title);
    expect(document.activeElement).toBe(heading);
    expect(document.title).toBe(`${title} | ${APP_NAME}`);
    expect(screen.getByText(`This step opens after ${after}.`)).toBeDefined();
    expect(screen.queryByRole("button", { name: "End session" })).toBeNull();
    expect(screen.queryAllByRole("button", { name: "Square" })).toHaveLength(0);
    expect(screen.queryByRole("region", { name: "This session" })).toBeNull();
  },
);

test("the page offers one way out, back to Board vision, and it works", async () => {
  await open("nb");

  const link = screen.getByRole("link", { name: "Back to Board vision" });
  expect(link.getAttribute("href")).toBe("/board-vision");
  fireEvent.click(link);

  expect(
    await screen.findByRole("heading", { level: 2, name: /^Find the square/ }),
  ).toBeDefined();
});

test("a locked address starts nothing and changes no progress", async () => {
  const fresh = progressWith({});
  await open("play", fresh);

  expect(getQueryClient().getQueryData(PROGRESS_KEY)).toBe(fresh);
  expect(screen.queryByTestId("prompt")).toBeNull();
});

test("the first step is always open", async () => {
  await open("fw");

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Find the square",
  );
  expect(screen.queryByText(/^This step opens after/)).toBeNull();
  expect(screen.getAllByRole("button", { name: "Square" })).toHaveLength(64);
});

test("a step opens once the one before it is mastered", async () => {
  await open("nw", unlocking("nw"));
  expect(screen.queryByText(/^This step opens after/)).toBeNull();
  expect(screen.getByRole("button", { name: "End session" })).toBeDefined();
});

test("a mastered step can be opened again", async () => {
  await open("nw", unlocking("play"));

  expect(screen.queryByText(/^This step opens after/)).toBeNull();
  expect(screen.getByRole("button", { name: "End session" })).toBeDefined();
});

test("a step stays locked when only a later one is mastered", async () => {
  await open("fb", progressWith({ nb: allMastered("nb") }));

  expect(
    screen.getByText(
      "This step opens after step 2: Name the square, White's side.",
    ),
  ).toBeDefined();
});

test("a step that already has answers stays open, as on the server, even when an earlier one is not mastered", async () => {
  await open("nb", progressWith({ nb: allMastered("nb") }));

  expect(screen.queryByText(/^This step opens after/)).toBeNull();
  expect(screen.getByRole("button", { name: "End session" })).toBeDefined();
});

test("the check waits for its day, and says when", async () => {
  await open("check", progressWith(everything(), 21));

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "2-minute check",
  );
  expect(screen.getByText(/^Next check in about 3 weeks\./)).toBeDefined();
  expect(screen.queryByRole("button", { name: "End session" })).toBeNull();
});

test("the practice mix is open once everything is mastered, even before the check is due", async () => {
  await open("mix", progressWith(everything(), 21));

  expect(screen.getByRole("button", { name: "End session" })).toBeDefined();
});

test("the check is open on its day", async () => {
  await open("check", unlocking("check"));

  expect(screen.getByRole("button", { name: "End session" })).toBeDefined();
});
