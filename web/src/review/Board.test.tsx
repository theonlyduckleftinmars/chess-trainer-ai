import { readFile } from "node:fs/promises";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { Chessboard } from "react-chessboard";
import { expect, test, vi } from "vitest";
import { Board } from "./Board";
import type { BoardView } from "./position";

vi.mock("react-chessboard", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-chessboard")>();
  return { ...actual, Chessboard: vi.fn(actual.Chessboard) };
});

const LAST_MOVE_TINT = "var(--last-move)";
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const plain: BoardView = {
  fen: START,
  played: null,
  better: null,
  human: null,
};

function lastOptions() {
  const calls = vi.mocked(Chessboard).mock.calls;
  return calls[calls.length - 1][0].options;
}

function motionPreference(reduce: boolean) {
  const listeners = new Set<() => void>();
  let current = reduce;
  vi.stubGlobal("matchMedia", (query: string) => ({
    get matches() {
      return current;
    },
    media: query,
    addEventListener: (_: string, listener: () => void) =>
      listeners.add(listener),
    removeEventListener: (_: string, listener: () => void) =>
      listeners.delete(listener),
  }));
  return (next: boolean) => {
    current = next;
    act(() => listeners.forEach((listener) => listener()));
  };
}

test("is one image named for the position, with the board inside an inert wrapper", () => {
  render(
    <Board
      view={plain}
      label="Starting position."
      caption="Starting position."
      orientation="white"
    />,
  );

  const image = screen.getByRole("img", { name: "Starting position." });
  expect(image.firstElementChild?.hasAttribute("inert")).toBe(true);
  expect(image.querySelectorAll("[data-piece]")).toHaveLength(32);
});

test("shows the position from the side it is asked for, without dragging", () => {
  render(<Board view={plain} label="x" caption="x" orientation="black" />);

  expect(lastOptions()).toMatchObject({
    position: START,
    boardOrientation: "black",
    allowDragging: false,
  });
});

test("marks the played squares and draws the better move", () => {
  render(
    <Board
      view={{
        fen: START,
        played: { from: "e2", to: "e4" },
        better: { from: "d2", to: "d4" },
        human: null,
      }}
      label="x"
      caption="x"
      orientation="white"
    />,
  );

  const { squareStyles, arrows } = lastOptions() ?? {};
  expect(Object.keys(squareStyles ?? {}).sort()).toEqual(["e2", "e4"]);
  expect(arrows).toEqual([
    { startSquare: "d2", endSquare: "d4", color: "var(--arrow-better)" },
  ]);
});

test("tints both squares of the move with the last-move colour, and no others", () => {
  render(
    <Board
      view={{ ...plain, played: { from: "g1", to: "f3" } }}
      label="x"
      caption="x"
      orientation="white"
    />,
  );

  const styles = lastOptions()?.squareStyles ?? {};
  expect(Object.keys(styles).sort()).toEqual(["f3", "g1"]);
  expect(styles.g1.backgroundColor).toBe(LAST_MOVE_TINT);
  expect(styles.f3.backgroundColor).toBe(LAST_MOVE_TINT);
});

test("gives the better move the better-move colour and the players-near-your-goal move its own", () => {
  render(
    <Board
      view={{
        ...plain,
        better: { from: "d2", to: "d4" },
        human: { from: "g1", to: "f3", san: "Nf3" },
      }}
      label="x"
      caption="x"
      orientation="white"
    />,
  );

  expect(lastOptions()?.arrows?.map((arrow) => arrow.color)).toEqual([
    "var(--arrow-goal)",
    "var(--arrow-better)",
  ]);
});

test("draws the move players near the goal play under the better move, in another color", () => {
  render(
    <Board
      view={{
        fen: START,
        played: { from: "e2", to: "e4" },
        better: { from: "d2", to: "d4" },
        human: { from: "g1", to: "f3", san: "Nf3" },
      }}
      label="x"
      caption="x"
      orientation="white"
    />,
  );

  const arrows = lastOptions()?.arrows ?? [];
  expect(arrows.map((arrow) => [arrow.startSquare, arrow.endSquare])).toEqual([
    ["g1", "f3"],
    ["d2", "d4"],
  ]);
  expect(arrows[1].color).not.toBe(arrows[0].color);
});

test("draws only that arrow when there is no better move", () => {
  render(
    <Board
      view={{
        fen: START,
        played: { from: "e2", to: "e4" },
        better: null,
        human: { from: "g1", to: "f3", san: "Nf3" },
      }}
      label="x"
      caption="x"
      orientation="white"
    />,
  );

  expect(lastOptions()?.arrows).toEqual([
    { startSquare: "g1", endSquare: "f3", color: expect.any(String) },
  ]);
});

test("marks and draws nothing for an ordinary position", () => {
  render(<Board view={plain} label="x" caption="x" orientation="white" />);

  expect(lastOptions()?.squareStyles).toEqual({});
  expect(lastOptions()?.arrows).toEqual([]);
});

test("animates pieces unless the player prefers reduced motion", () => {
  motionPreference(false);
  render(<Board view={plain} label="x" caption="x" orientation="white" />);

  expect(lastOptions()?.showAnimations).toBe(true);
});

test("does not animate when the player prefers reduced motion", () => {
  motionPreference(true);
  render(<Board view={plain} label="x" caption="x" orientation="white" />);

  expect(lastOptions()?.showAnimations).toBe(false);
});

test("follows the preference when it changes while the page is open", () => {
  const change = motionPreference(false);
  render(<Board view={plain} label="x" caption="x" orientation="white" />);
  expect(lastOptions()?.showAnimations).toBe(true);

  change(true);
  expect(lastOptions()?.showAnimations).toBe(false);

  change(false);
  expect(lastOptions()?.showAnimations).toBe(true);
});

test("prints the caption and the key under the image, hidden from screen readers", () => {
  render(
    <Board
      view={plain}
      label="Chess board. Starting position."
      caption="Starting position."
      orientation="white"
    />,
  );

  const image = screen.getByRole("img", {
    name: "Chess board. Starting position.",
  });
  const caption = screen.getByText("Starting position.");
  expect(caption.getAttribute("aria-hidden")).toBe("true");
  expect(image.contains(caption)).toBe(false);
  for (const text of [
    "Better move",
    "Players near your goal",
    "The move you played",
  ]) {
    const row = screen.getByText(text);
    expect(row.closest("[aria-hidden=true]")).not.toBeNull();
    expect(image.contains(row)).toBe(false);
  }
});

test("prints only the key rows it is given, and no key when it is given none", () => {
  const { rerender } = render(
    <Board
      view={plain}
      label="x"
      caption="x"
      orientation="white"
      keyRows={["better", "played"]}
    />,
  );

  expect(screen.getByText("Better move")).toBeDefined();
  expect(screen.getByText("The move you played")).toBeDefined();
  expect(screen.queryByText("Players near your goal")).toBeNull();

  rerender(
    <Board
      view={plain}
      label="x"
      caption="x"
      orientation="white"
      keyRows={[]}
    />,
  );

  expect(screen.queryByText("Better move")).toBeNull();
  expect(screen.queryByText("The move you played")).toBeNull();
});

test("slides pieces for 280 ms and paints every arrow at full strength", () => {
  render(<Board view={plain} label="x" caption="x" orientation="white" />);

  expect(lastOptions()).toMatchObject({
    animationDurationInMs: 280,
    arrowOptions: { opacity: 1, arrowStartOffset: 0 },
  });
});

test("puts the click layer beside the inert wrapper, after it, so it is not inert", () => {
  const onSquare = vi.fn();
  render(
    <Board
      view={plain}
      label="x"
      caption="x"
      orientation="white"
      onSquare={onSquare}
    />,
  );

  const image = screen.getByRole("img", { name: "x" });
  const layer = image.querySelector("[data-tap]")!.parentElement!;
  expect(image.children[1]).toBe(layer);
  expect(layer.closest("[inert]")).toBeNull();
  expect(layer.getAttribute("aria-hidden")).toBe("true");
  expect(layer.children).toHaveLength(64);
  expect(layer.querySelectorAll("[tabindex], button, a")).toHaveLength(0);
});

test("draws no click layer unless it is asked for one", () => {
  render(<Board view={plain} label="x" caption="x" orientation="white" />);

  expect(document.querySelector("[data-tap]")).toBeNull();
});

test.each([
  ["white", "a8", "h1"],
  ["black", "h1", "a8"],
] as const)(
  "lays the cells out for the board from %s's side, and reports the tapped square",
  (orientation, first, last) => {
    const onSquare = vi.fn();
    render(
      <Board
        view={plain}
        label="x"
        caption="x"
        orientation={orientation}
        onSquare={onSquare}
      />,
    );

    const cells = [...document.querySelectorAll<HTMLElement>("[data-tap]")];
    expect([cells[0], cells[63]].map((cell) => cell.dataset.tap)).toEqual([
      first,
      last,
    ]);
    expect(new Set(cells.map((cell) => cell.dataset.tap)).size).toBe(64);
    expect(cells[9].dataset.tap).toBe(orientation === "white" ? "b7" : "g2");

    fireEvent.click(cells[9]);
    expect(onSquare).toHaveBeenCalledExactlyOnceWith(cells[9].dataset.tap);
  },
);

test("marks each kind of square by its own shape, and keeps the last-move tint under a mark", async () => {
  render(
    <Board
      view={{ ...plain, played: { from: "e2", to: "e4" } }}
      label="x"
      caption="x"
      orientation="white"
      marks={{
        e2: "select",
        e3: "target",
        e4: "capture",
        d5: "hint",
      }}
    />,
  );

  const styles = lastOptions()?.squareStyles ?? {};
  expect(Object.keys(styles).sort()).toEqual(["d5", "e2", "e3", "e4"]);
  const shapes = ["e2", "e3", "e4", "d5"].map(
    (square) => styles[square].backgroundImage,
  );
  expect(new Set(shapes).size).toBe(4);
  expect(styles.e2.backgroundColor).toBe(LAST_MOVE_TINT);
  expect(styles.e4.backgroundColor).toBe(LAST_MOVE_TINT);
  expect(styles.e3.backgroundColor).toBeUndefined();
  expect(shapes.join()).not.toContain("--last-move");
  expect(shapes.join()).toContain("var(--mark-select)");
  expect(await readFile("src/index.css", "utf8")).toContain("--mark-select:");
});

test("draws each coordinate in the token for the colour of its square", () => {
  render(<Board view={plain} label="x" caption="x" orientation="white" />);

  const options = lastOptions();
  expect(options?.lightSquareStyle?.backgroundColor).toBe("var(--sq-light)");
  expect(options?.lightSquareNotationStyle?.color).toBe(
    "var(--sq-coord-on-light)",
  );
  expect(options?.darkSquareStyle?.backgroundColor).toBe("var(--sq-dark)");
  expect(options?.darkSquareNotationStyle?.color).toBe(
    "var(--sq-coord-on-dark)",
  );
});

test("takes every board colour from a token that index.css defines", async () => {
  const tokens = await readFile("src/index.css", "utf8");
  render(
    <Board
      view={{
        fen: START,
        played: { from: "e2", to: "e4" },
        better: { from: "d2", to: "d4" },
        human: { from: "g1", to: "f3", san: "Nf3" },
      }}
      label="x"
      caption="x"
      orientation="white"
    />,
  );

  const { arrows, squareStyles, ...rest } = lastOptions() ?? {};
  const used = JSON.stringify([arrows, squareStyles, rest]).matchAll(
    /var\((--[a-z-]+)\)/g,
  );
  const names = new Set([...used].map((found) => found[1]));
  expect([...names].sort()).toEqual([
    "--arrow-better",
    "--arrow-goal",
    "--last-move",
    "--sq-coord-on-dark",
    "--sq-coord-on-light",
    "--sq-dark",
    "--sq-light",
  ]);
  for (const name of names) expect(tokens).toContain(`${name}:`);
});
