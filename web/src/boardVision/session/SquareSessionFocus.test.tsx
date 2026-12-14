import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import {
  asked,
  clock,
  find,
  marked,
  other,
  typeName,
} from "@/test/boardVisionSession";
import { unlocking } from "@/test/boardVisionProgress";
import { renderAt, session } from "@/test/helpers";
import { SESSION_SIZE, type Prompt } from "../mastery";

vi.mock("./queues", async (original) => ({
  ...(await original<typeof import("./queues")>()),
  startQueue: (): Prompt[] =>
    Array.from({ length: SESSION_SIZE }, (_, at) => ({
      step: at % 2 === 0 ? "nw" : "fb",
      item: at % 2 === 0 ? "c4" : "f7",
    })),
}));

const hud = () => screen.getByRole("region", { name: "This session" });
const cursor = () => document.querySelector("button[tabindex='0']");

test("a check moves between a Name prompt and a Find prompt from Black's side, naming each", async () => {
  clock();
  await renderAt("/board-vision/session/check", session, unlocking("check"));

  expect(
    within(hud()).getByText("Name the marked square, White's side"),
  ).toBeDefined();
  expect(
    screen.getByRole("img", { name: /^Board with one square marked/ }),
  ).toBeDefined();
  typeName(marked());

  expect(within(hud()).getByText("Find, Black's side")).toBeDefined();
  expect(asked()).toBe("f7");
  expect(
    screen.getByRole("group", { name: /^Board seen from Black's side/ }),
  ).toBeDefined();
  expect(
    screen.getAllByRole("button", { name: "Square" })[0]!.dataset.square,
  ).toBe("h1");
});

test("when the focus was in the answer, it follows the answer to the next board", async () => {
  clock();
  await renderAt("/board-vision/session/check", session, unlocking("check"));
  const input = screen.getByLabelText(
    "The square's name: its letter, then its number",
  );
  input.focus();

  typeName(marked());

  expect(document.activeElement).toBe(cursor());

  find(other(asked()));
  await waitFor(
    () =>
      expect(
        within(hud()).getByText("Name the marked square, White's side"),
      ).toBeDefined(),
    { timeout: 3000 },
  );
  expect(document.activeElement).toBe(
    screen.getByLabelText("The square's name: its letter, then its number"),
  );
});

test("when the focus was elsewhere, the answer does not take it", async () => {
  clock();
  await renderAt("/board-vision/session/check", session, unlocking("check"));
  const end = screen.getByRole("button", { name: "End session" });
  end.focus();

  typeName(marked());

  expect(document.activeElement).toBe(end);
});

test("the board's cursor stays one tab stop after the board changes", async () => {
  clock();
  await renderAt("/board-vision/session/check", session, unlocking("check"));
  typeName(marked());

  fireEvent.keyDown(cursor()!, { key: "ArrowUp" });

  expect(
    screen
      .getAllByRole("button", { name: "Square" })
      .filter((square) => square.tabIndex === 0),
  ).toHaveLength(1);
});
