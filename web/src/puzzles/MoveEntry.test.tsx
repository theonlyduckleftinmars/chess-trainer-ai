import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { Chessboard } from "react-chessboard";
import { beforeEach, expect, test, vi } from "vitest";
import { setMoveList } from "@/lib/useMoveList";
import { MoveEntry } from "./MoveEntry";

vi.mock("react-chessboard", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-chessboard")>();
  return { ...actual, Chessboard: vi.fn(actual.Chessboard) };
});

beforeEach(() => setMoveList(true));

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const BLACK_TO_MOVE =
  "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1";
const TWO_TAKERS = "4k3/8/8/8/2p5/1P6/8/4KB2 w - - 0 1";
const PROMOTING = "8/P6k/8/8/8/8/8/K7 w - - 0 1";

function show(
  fen: string,
  extra: { orientation?: "white" | "black"; hint?: string } = {},
) {
  const onMove = vi.fn();
  const view = render(
    <MoveEntry
      fen={fen}
      orientation="white"
      label="Chess board."
      caption="A position."
      onMove={onMove}
      {...extra}
    />,
  );
  return { onMove, ...view };
}

const tap = (square: string) =>
  fireEvent.click(document.querySelector(`[data-tap="${square}"]`)!);

const choose = (value: string) =>
  fireEvent.change(screen.getByRole("combobox", { name: "Your move" }), {
    target: { value },
  });

const play = () =>
  fireEvent.click(screen.getByRole("button", { name: "Play" }));

function marks() {
  const calls = vi.mocked(Chessboard).mock.calls;
  return Object.fromEntries(
    Object.entries(calls[calls.length - 1][0].options?.squareStyles ?? {}).map(
      ([square, style]) => [square, Object.keys(style).length],
    ),
  );
}

test("offers only the legal moves, after a first option that is not one", () => {
  show(START);

  const options = within(
    screen.getByRole("combobox", { name: "Your move" }),
  ).getAllByRole("option");

  expect(options[0].textContent).toBe("Choose a move");
  expect(options).toHaveLength(21);
  expect(options.map((option) => option.textContent)).toContain(
    "Knight g1 to f3 (Nf3)",
  );
  expect(options.map((option) => option.getAttribute("value"))).not.toContain(
    "e2e5",
  );
});

test("tells a bishop's capture from a pawn's, whatever the case", () => {
  show(TWO_TAKERS);

  const options = screen
    .getAllByRole("option")
    .map((option) => option.textContent?.toLowerCase() ?? "")
    .filter((text) => text.includes("takes c4"));

  expect(options).toEqual([
    "bishop f1 takes c4 (bxc4)",
    "pawn b3 takes c4 (bxc4)",
  ]);
});

test("reports the chosen move in UCI when Play is pressed, then starts over", () => {
  const { onMove } = show(START);

  choose("g1f3");
  play();

  expect(onMove).toHaveBeenCalledExactlyOnceWith("g1f3");
  expect(
    (screen.getByRole("combobox", { name: "Your move" }) as HTMLSelectElement)
      .value,
  ).toBe("");
});

test("gives a message, not a move, when Play is pressed with nothing chosen", () => {
  const { onMove } = show(START);

  play();

  expect(screen.getByRole("alert").textContent).toBe("Choose a move first.");
  expect(onMove).not.toHaveBeenCalled();
  expect(document.activeElement).toBe(
    screen.getByRole("combobox", { name: "Your move" }),
  );

  choose("e2e4");

  expect(screen.queryByRole("alert")).toBeNull();
});

test("keeps focus on the select after a move", () => {
  show(START);

  choose("e2e4");
  play();

  expect(document.activeElement).toBe(
    screen.getByRole("combobox", { name: "Your move" }),
  );
});

test("lists every promotion for the keyboard", () => {
  const { onMove } = show(PROMOTING);

  const promotions = screen
    .getAllByRole("option")
    .filter((option) => option.textContent?.startsWith("Pawn a7"));
  expect(promotions.map((option) => option.getAttribute("value"))).toEqual([
    "a7a8q",
    "a7a8r",
    "a7a8b",
    "a7a8n",
  ]);

  choose("a7a8n");
  play();

  expect(onMove).toHaveBeenCalledWith("a7a8n");
});

test("sends a move after one tap on a piece and one on a target", () => {
  const { onMove } = show(START);

  tap("e2");
  expect(onMove).not.toHaveBeenCalled();
  tap("e4");

  expect(onMove).toHaveBeenCalledExactlyOnceWith("e2e4");
  expect(marks()).toEqual({});
});

test("promotes to a queen when a pawn is tapped onto the last rank", () => {
  const { onMove } = show(PROMOTING);

  tap("a7");
  tap("a8");

  expect(onMove).toHaveBeenCalledExactlyOnceWith("a7a8q");
});

test("never sends a move from two taps on one square, the way a screen reader's activate clicks", () => {
  const { onMove } = show(START);

  tap("e2");
  tap("e2");
  tap("e2");
  tap("e2");

  expect(onMove).not.toHaveBeenCalled();
  expect(marks()).toEqual({});
});

test("marks the picked piece and its targets, and clears them on any other tap", () => {
  show(START);

  tap("g1");
  expect(Object.keys(marks()).sort()).toEqual(["f3", "g1", "h3"]);

  tap("d4");
  expect(marks()).toEqual({});
});

test("moves the pick to another of the player's pieces, and ignores the opponent's", () => {
  show(START);

  tap("g1");
  tap("b1");
  expect(Object.keys(marks()).sort()).toEqual(["a3", "b1", "c3"]);

  tap("e7");
  expect(marks()).toEqual({});
});

test("picks a piece that cannot move, with no target", () => {
  show(START);

  tap("a1");

  expect(Object.keys(marks())).toEqual(["a1"]);
});

test("plays the side whose turn it is", () => {
  const { onMove } = show(BLACK_TO_MOVE, { orientation: "black" });

  tap("e2");
  expect(marks()).toEqual({});
  tap("e7");
  tap("e5");

  expect(onMove).toHaveBeenCalledExactlyOnceWith("e7e5");
});

test("shows the hint square without picking anything", () => {
  show(START, { hint: "d2" });

  expect(Object.keys(marks())).toEqual(["d2"]);
});

test("starts over when the position changes", () => {
  const { rerender } = show(START);
  tap("e2");
  choose("d2d4");

  rerender(
    <MoveEntry
      fen={BLACK_TO_MOVE}
      orientation="white"
      label="Chess board."
      caption="A position."
      onMove={vi.fn()}
    />,
  );

  expect(marks()).toEqual({});
  expect(
    (screen.getByRole("combobox", { name: "Your move" }) as HTMLSelectElement)
      .value,
  ).toBe("");
});

test("leaves the board without a tab stop of its own, so the select and Play are the only two", () => {
  show(START);

  const stops = [...document.querySelectorAll<HTMLElement>("*")].filter(
    (element) => element.tabIndex >= 0 && !element.closest("[inert]"),
  );

  expect(stops.map((element) => element.localName)).toEqual([
    "select",
    "button",
  ]);
});

test("while a check is pending, Play is busy and neither the list nor a tap sends a second move", () => {
  const onMove = vi.fn();
  render(
    <MoveEntry
      fen={START}
      orientation="white"
      label="Chess board."
      caption="A position."
      pending
      onMove={onMove}
    />,
  );

  const button = screen.getByRole("button", { name: "Play" });
  expect((button as HTMLButtonElement).disabled).toBe(true);
  expect(button.getAttribute("aria-busy")).toBe("true");
  choose("e2e4");
  fireEvent.submit(button.closest("form")!);
  tap("e2");
  tap("e4");

  expect(onMove).not.toHaveBeenCalled();
  expect(document.activeElement).toBe(
    screen.getByRole("combobox", { name: "Your move" }),
  );
});

const LINE = "Drag your piece to its square.";
const control = () =>
  screen.queryByRole("button", { name: "Choose moves from a list" });
const tabStops = () =>
  [...document.querySelectorAll<HTMLElement>("*")].filter(
    (element) => element.tabIndex >= 0 && !element.closest("[inert]"),
  );

test("with the list off, there is no select and no Play, only the drag line and one control straight after it", () => {
  setMoveList(false);
  show(START);

  expect(screen.queryByRole("combobox")).toBeNull();
  expect(screen.queryByRole("button", { name: "Play" })).toBeNull();
  const line = screen.getByText(LINE);
  expect(line.closest("[aria-hidden='true']")).toBeNull();
  expect(line.nextElementSibling).toBe(control());
  expect(tabStops()).toEqual([control()]);
});

test("with the list on, there is no control and the form follows the drag line", () => {
  show(START);

  expect(control()).toBeNull();
  expect(screen.getByText(LINE).nextElementSibling?.localName).toBe("form");
});

test("the control turns the list on, takes the control's place and puts focus on the select", () => {
  setMoveList(false);
  show(START);

  fireEvent.click(control()!);

  expect(control()).toBeNull();
  expect(document.activeElement).toBe(
    screen.getByRole("combobox", { name: "Your move" }),
  );
  expect(localStorage.getItem("puzzle-move-list")).toBe("on");
});

test("the list stays for the next puzzle, and goes when the setting is turned off", () => {
  setMoveList(false);
  const { rerender } = show(START);
  fireEvent.click(control()!);
  const next = (fen: string) =>
    rerender(
      <MoveEntry
        fen={fen}
        orientation="white"
        label="Chess board."
        caption="A position."
        onMove={vi.fn()}
      />,
    );

  next(BLACK_TO_MOVE);
  expect(screen.getByRole("combobox", { name: "Your move" })).toBeDefined();
  expect(document.activeElement).not.toBe(
    screen.getByRole("combobox", { name: "Your move" }),
  );

  act(() => setMoveList(false));

  expect(screen.queryByRole("combobox")).toBeNull();
  expect(control()).not.toBeNull();
});

test("a failed write still shows the list for this page load", () => {
  setMoveList(false);
  show(START);
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new DOMException("full", "QuotaExceededError");
  });

  fireEvent.click(control()!);

  expect(screen.getByRole("combobox", { name: "Your move" })).toBeDefined();
});
