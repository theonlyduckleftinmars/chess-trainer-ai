import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { SessionBoard } from "./SessionBoard";

const LABEL = "Board seen from White's side, no coordinates.";

function squareButtons() {
  return screen.getAllByRole("button", { name: "Square" });
}

function at(square: string) {
  const found = document.querySelector<HTMLElement>(
    `[data-square="${square}"]`,
  );
  if (!found) throw new Error(`no square ${square}`);
  return found;
}

test("a live board is 64 buttons that are all named only Square, with one tab stop", () => {
  render(<SessionBoard side="white" label={LABEL} onPick={vi.fn()} />);

  expect(squareButtons()).toHaveLength(64);
  expect(screen.getAllByRole("button")).toHaveLength(64);
  expect(
    squareButtons().filter((button) => button.tabIndex === 0),
  ).toHaveLength(1);
  expect(screen.getByRole("group", { name: LABEL })).toBeDefined();
  expect(document.body.textContent).toBe("");
});

test("the board is seen from White's side or from Black's side", () => {
  const { rerender } = render(
    <SessionBoard side="white" label={LABEL} onPick={vi.fn()} />,
  );
  const names = () =>
    squareButtons().map((button) => button.getAttribute("data-square"));

  expect(names().slice(0, 2)).toEqual(["a8", "b8"]);
  expect(names()[63]).toBe("h1");

  rerender(<SessionBoard side="black" label={LABEL} onPick={vi.fn()} />);

  expect(names().slice(0, 2)).toEqual(["h1", "g1"]);
  expect(names()[63]).toBe("a8");
});

test("a1 is a dark square and h1 a light one", () => {
  render(<SessionBoard side="white" label={LABEL} onPick={vi.fn()} />);

  expect(at("a1").className).toContain("bg-square-dark");
  expect(at("h1").className).toContain("bg-square-light");
});

test("the cursor starts on e2 and the arrow keys move it, one tab stop at a time", () => {
  render(<SessionBoard side="white" label={LABEL} onPick={vi.fn()} />);
  const start = at("e2");
  expect(start.tabIndex).toBe(0);

  start.focus();
  fireEvent.keyDown(start, { key: "ArrowUp" });

  expect(document.activeElement).toBe(at("e3"));
  expect(at("e3").tabIndex).toBe(0);
  expect(at("e2").tabIndex).toBe(-1);
  expect(
    squareButtons().filter((button) => button.tabIndex === 0),
  ).toHaveLength(1);

  fireEvent.keyDown(at("e3"), { key: "ArrowRight" });
  expect(document.activeElement).toBe(at("f3"));
  fireEvent.keyDown(at("f3"), { key: "ArrowDown" });
  expect(document.activeElement).toBe(at("f2"));
  fireEvent.keyDown(at("f2"), { key: "ArrowLeft" });
  expect(document.activeElement).toBe(at("e2"));
});

test("the cursor stops at the edges instead of wrapping to the next row", () => {
  render(<SessionBoard side="white" label={LABEL} onPick={vi.fn()} />);

  at("a8").focus();
  fireEvent.keyDown(at("a8"), { key: "ArrowLeft" });
  fireEvent.keyDown(at("a8"), { key: "ArrowUp" });
  expect(document.activeElement).toBe(at("a8"));

  at("h1").focus();
  fireEvent.keyDown(at("h1"), { key: "ArrowRight" });
  fireEvent.keyDown(at("h1"), { key: "ArrowDown" });
  expect(document.activeElement).toBe(at("h1"));
});

test("arrow keys follow the screen on a board seen from Black's side", () => {
  render(<SessionBoard side="black" label={LABEL} onPick={vi.fn()} />);
  const start = squareButtons()[52]!;

  start.focus();
  fireEvent.keyDown(start, { key: "ArrowRight" });

  expect(document.activeElement).toBe(squareButtons()[53]);
});

test("picking a square reports its name and moves the cursor there", () => {
  const onPick = vi.fn();
  render(<SessionBoard side="white" label={LABEL} onPick={onPick} />);

  fireEvent.click(at("c4"));

  expect(onPick).toHaveBeenCalledWith("c4");
  expect(at("c4").tabIndex).toBe(0);
  expect(at("e2").tabIndex).toBe(-1);
});

test("a square shows the mark it is given, and a flash also shows its name without announcing it", () => {
  render(
    <SessionBoard
      side="white"
      label={LABEL}
      onPick={vi.fn()}
      marks={{ c7: "flash", a1: "wrong", h8: "right", d4: "target" }}
    />,
  );

  expect(at("c7").getAttribute("data-mark")).toBe("flash");
  expect(at("a1").getAttribute("data-mark")).toBe("wrong");
  expect(at("h8").getAttribute("data-mark")).toBe("right");
  expect(at("d4").getAttribute("data-mark")).toBe("target");
  expect(at("b2").hasAttribute("data-mark")).toBe(false);
  const name = within(at("c7")).getByText("c7");
  expect(name.getAttribute("aria-hidden")).toBe("true");
  expect(at("c7").getAttribute("aria-label")).toBe("Square");
  expect(within(at("d4")).queryByText("d4")).toBeNull();
});

test("without a pick handler the board is a picture, with no buttons, and its label does not name a square", () => {
  render(
    <SessionBoard
      side="white"
      label="Board with one square marked. Its name is not read out."
      marks={{ g5: "target" }}
    />,
  );

  expect(screen.queryAllByRole("button")).toHaveLength(0);
  expect(
    screen.getByRole("img", {
      name: "Board with one square marked. Its name is not read out.",
    }),
  ).toBeDefined();
  expect(at("g5").getAttribute("data-mark")).toBe("target");
});

test("pieces, a selection, square names and arrows are optional extras a later session can add", () => {
  render(
    <SessionBoard
      side="white"
      label="Board"
      onPick={vi.fn()}
      squareLabel={(square) =>
        square === "g1" ? "White knight" : "Empty square"
      }
      pieces={{ g1: <svg data-testid="knight" /> }}
      selected="g1"
      arrows={[
        { from: "g1", to: "f3", tone: "answer" },
        { from: "g1", to: "h3", tone: "try" },
      ]}
    />,
  );

  expect(screen.getAllByRole("button", { name: "Empty square" })).toHaveLength(
    63,
  );
  const knight = screen.getByRole("button", { name: "White knight" });
  expect(within(knight).getByTestId("knight")).toBeDefined();
  expect(knight.getAttribute("data-mark")).toBe("selected");
  expect(knight.querySelector("[aria-hidden='true']")).not.toBeNull();
  const arrows = document.querySelectorAll(
    "svg[aria-hidden='true'] g[data-tone]",
  );
  expect([...arrows].map((arrow) => arrow.getAttribute("data-tone"))).toEqual([
    "answer",
    "try",
  ]);
});

test("a board with no arrows draws no overlay", () => {
  render(<SessionBoard side="white" label="Board" onPick={vi.fn()} />);

  expect(document.querySelector("g[data-tone]")).toBeNull();
});
