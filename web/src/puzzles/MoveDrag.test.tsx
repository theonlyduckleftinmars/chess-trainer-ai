import { fireEvent, render } from "@testing-library/react";
import { Chessboard } from "react-chessboard";
import { beforeEach, expect, test, vi } from "vitest";
import { setMoveList } from "@/lib/useMoveList";
import { MoveEntry } from "./MoveEntry";

vi.mock("react-chessboard", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-chessboard")>();
  return { ...actual, Chessboard: vi.fn(actual.Chessboard) };
});

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const BLACK_TO_MOVE =
  "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1";
const PROMOTING = "8/P6k/8/8/8/8/8/K7 w - - 0 1";
const SIDE = 800;
const CELL = SIDE / 8;

beforeEach(() => {
  setMoveList(false);
  document.elementFromPoint = vi.fn(() => layer().firstElementChild);
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue(
    new DOMRect(0, 0, SIDE, SIDE),
  );
});

function show(
  fen = START,
  extra: { orientation?: "white" | "black"; pending?: boolean } = {},
) {
  const onMove = vi.fn();
  const element = (pending: boolean) => (
    <MoveEntry
      fen={fen}
      orientation={extra.orientation ?? "white"}
      label="Chess board."
      caption="A position."
      pending={pending}
      onMove={onMove}
    />
  );
  const view = render(element(extra.pending ?? false));
  return {
    onMove,
    pend: (pending: boolean) => view.rerender(element(pending)),
  };
}

const layer = () => document.querySelector("[data-tap]")!.parentElement!;
const centre = (square: string, orientation = "white") => {
  const col = "abcdefgh".indexOf(square[0]);
  const row = Number(square[1]) - 1;
  const [x, y] = orientation === "white" ? [col, 7 - row] : [7 - col, row];
  return { clientX: x * CELL + CELL / 2, clientY: y * CELL + CELL / 2 };
};
const pointer = { pointerId: 1, isPrimary: true, button: 0 };
const press = (square: string, orientation?: string) =>
  fireEvent.pointerDown(layer(), {
    ...pointer,
    ...centre(square, orientation),
  });
const moveTo = (square: string, orientation?: string) =>
  fireEvent.pointerMove(layer(), {
    ...pointer,
    ...centre(square, orientation),
  });
const release = (square: string, orientation?: string) =>
  fireEvent.pointerUp(layer(), { ...pointer, ...centre(square, orientation) });
const click = (square: string) =>
  fireEvent.click(document.querySelector(`[data-tap="${square}"]`)!);

function drag(from: string, to: string, orientation?: string) {
  press(from, orientation);
  moveTo(to, orientation);
  release(to, orientation);
  click(to);
}

const lastOptions = () => {
  const calls = vi.mocked(Chessboard).mock.calls;
  return calls[calls.length - 1][0].options!;
};
const placement = () => (lastOptions().position as string).split(" ")[0];
const marked = () => Object.keys(lastOptions().squareStyles ?? {}).sort();
const copy = () => layer().querySelector<HTMLElement>("svg")?.parentElement;
const START_PLACEMENT = START.split(" ")[0];
const WITHOUT_E2 = "rnbqkbnr/pppppppp/8/8/8/8/PPPP1PPP/RNBQKBNR";

test("a piece dragged to a legal square sends that move once, and the click that follows sends nothing more", () => {
  const { onMove } = show();

  drag("e2", "e4");

  expect(onMove).toHaveBeenCalledExactlyOnceWith("e2e4");
  expect(marked()).toEqual([]);
});

test("a piece dragged on a board turned around lands on the right square", () => {
  const { onMove } = show(BLACK_TO_MOVE, { orientation: "black" });

  drag("e7", "e5", "black");

  expect(onMove).toHaveBeenCalledExactlyOnceWith("e7e5");
});

test("lifts the piece off its square and marks its targets, with no animation on the board", () => {
  show();

  press("g1");
  moveTo("g1");
  expect(placement()).toBe(START_PLACEMENT);
  fireEvent.pointerMove(layer(), { ...pointer, clientX: 700, clientY: 700 });

  expect(marked()).toEqual(["f3", "g1", "h3"]);
  expect(placement()).toBe("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKB1R");
  expect(lastOptions().showAnimations).toBe(false);
});

test("a press lifts the piece only once it has moved 4 pixels, and a tap before that still picks", () => {
  const { onMove } = show();
  const from = centre("e2");

  press("e2");
  fireEvent.pointerMove(layer(), {
    ...pointer,
    clientX: from.clientX + 3,
    clientY: from.clientY,
  });
  expect(placement()).toBe(START_PLACEMENT);
  expect(copy()).toBeUndefined();
  fireEvent.pointerMove(layer(), {
    ...pointer,
    clientX: from.clientX + 4,
    clientY: from.clientY,
  });
  expect(placement()).toBe(WITHOUT_E2);
  expect(copy()).not.toBeUndefined();
  fireEvent.keyDown(window, { key: "Escape" });
  release("e2");
  expect(onMove).not.toHaveBeenCalled();

  press("e2");
  release("e2");
  click("e2");
  click("e4");
  expect(onMove).toHaveBeenCalledExactlyOnceWith("e2e4");
});

test("a drop on a square that is no target puts the piece back and sends nothing", () => {
  const { onMove } = show();

  press("e2");
  moveTo("e5");
  expect(placement()).toBe(WITHOUT_E2);
  release("e5");
  click("e5");

  expect(onMove).not.toHaveBeenCalled();
  expect(placement()).toBe(START_PLACEMENT);
  expect(marked()).toEqual([]);
  expect(copy()).toBeUndefined();
});

test("a drop on its own square, after a drag, sends nothing and the click picks nothing", () => {
  const { onMove } = show();

  press("e2");
  fireEvent.pointerMove(layer(), {
    ...pointer,
    clientX: centre("e2").clientX + 20,
    clientY: centre("e2").clientY,
  });
  expect(placement()).toBe(WITHOUT_E2);
  release("e2");
  click("e2");

  expect(onMove).not.toHaveBeenCalled();
  expect(placement()).toBe(START_PLACEMENT);
  expect(marked()).toEqual([]);
});

test("a drop outside the board puts the piece back and sends nothing", () => {
  const { onMove } = show();

  press("e2");
  moveTo("e4");
  expect(placement()).toBe(WITHOUT_E2);
  fireEvent.pointerMove(layer(), { ...pointer, clientX: 900, clientY: 300 });
  fireEvent.pointerUp(layer(), { ...pointer, clientX: 900, clientY: 300 });

  expect(onMove).not.toHaveBeenCalled();
  expect(placement()).toBe(START_PLACEMENT);
});

test.each([
  ["the bottom bar", () => document.createElement("nav")],
  ["nothing on the page", () => null],
])(
  "a release where %s is on top of the board puts the piece back and sends nothing",
  (_, topmost) => {
    const { onMove } = show();
    vi.mocked(document.elementFromPoint).mockReturnValue(topmost());

    press("e2");
    moveTo("e4");
    expect(placement()).toBe(WITHOUT_E2);
    release("e4");
    click("e4");

    expect(onMove).not.toHaveBeenCalled();
    expect(placement()).toBe(START_PLACEMENT);
    expect(marked()).toEqual([]);
    expect(copy()).toBeUndefined();
  },
);

test("Escape puts the piece back, and the release after it sends nothing", () => {
  const { onMove } = show();

  press("e2");
  moveTo("e4");
  expect(placement()).toBe(WITHOUT_E2);
  fireEvent.keyDown(window, { key: "Escape" });
  expect(placement()).toBe(START_PLACEMENT);
  expect(copy()).toBeUndefined();
  release("e4");
  click("e4");

  expect(onMove).not.toHaveBeenCalled();
  expect(marked()).toEqual([]);
});

test("another key leaves the drag going", () => {
  const { onMove } = show();

  press("e2");
  moveTo("e4");
  fireEvent.keyDown(window, { key: "a" });
  release("e4");

  expect(onMove).toHaveBeenCalledExactlyOnceWith("e2e4");
});

test("a cancelled pointer puts the piece back and sends nothing", () => {
  const { onMove } = show();

  press("e2");
  moveTo("e4");
  expect(placement()).toBe(WITHOUT_E2);
  fireEvent.pointerCancel(layer(), { ...pointer, ...centre("e4") });
  click("e4");

  expect(onMove).not.toHaveBeenCalled();
  expect(placement()).toBe(START_PLACEMENT);
  expect(marked()).toEqual([]);
});

test("a lost pointer capture puts the piece back and sends nothing", () => {
  const { onMove } = show();

  press("e2");
  moveTo("e4");
  expect(placement()).toBe(WITHOUT_E2);
  fireEvent.lostPointerCapture(layer(), { ...pointer, ...centre("e4") });
  click("e4");

  expect(onMove).not.toHaveBeenCalled();
  expect(placement()).toBe(START_PLACEMENT);
  expect(copy()).toBeUndefined();
  expect(marked()).toEqual([]);
});

test("a square handing its pointer capture to the board leaves the drag going", () => {
  const { onMove } = show();

  press("e2");
  moveTo("e4");
  fireEvent.lostPointerCapture(document.querySelector('[data-tap="e2"]')!, {
    ...pointer,
    ...centre("e4"),
  });
  release("e4");

  expect(onMove).toHaveBeenCalledExactlyOnceWith("e2e4");
});

test("the opponent's piece, an empty square and a second finger start no drag", () => {
  const { onMove } = show();

  for (const square of ["e7", "e4"]) {
    press(square);
    moveTo("e5");
    release("e5");
  }
  fireEvent.pointerDown(layer(), {
    ...pointer,
    isPrimary: false,
    pointerId: 2,
    ...centre("e2"),
  });
  fireEvent.pointerMove(layer(), { ...pointer, pointerId: 2, ...centre("e4") });
  fireEvent.pointerDown(layer(), { ...pointer, button: 2, ...centre("e2") });
  moveTo("e4");

  expect(placement()).toBe(START_PLACEMENT);
  expect(copy()).toBeUndefined();
  expect(onMove).not.toHaveBeenCalled();

  drag("e2", "e4");

  expect(onMove).toHaveBeenCalledExactlyOnceWith("e2e4");
});

test("a pawn dragged onto the last rank becomes a queen", () => {
  const { onMove } = show(PROMOTING);

  drag("a7", "a8");

  expect(onMove).toHaveBeenCalledExactlyOnceWith("a7a8q");
});

test("a drag takes no move while a check is pending, even one begun just before", () => {
  const { onMove, pend } = show();

  pend(true);
  press("e2");
  moveTo("e4");
  expect(copy()).toBeUndefined();
  release("e4");
  pend(false);
  press("e2");
  moveTo("e4");
  expect(placement()).toBe(WITHOUT_E2);
  pend(true);
  release("e4");

  expect(onMove).not.toHaveBeenCalled();
  expect(placement()).toBe(START_PLACEMENT);
});

test("the lifted copy is a hidden piece that moves by transform, stays on the board, and costs no render of the board", () => {
  show();

  press("e2");
  moveTo("e3");
  const held = copy()!;
  const rendered = vi.mocked(Chessboard).mock.calls.length;
  const offset = () => {
    const [x, y = "0"] = [...held.style.transform.matchAll(/-?[\d.]+/g)].map(
      (found) => found[0],
    );
    return [Number(x), Number(y)];
  };
  expect(held.closest("[aria-hidden='true']")).not.toBeNull();
  expect(held.className).toContain("pointer-events-none");
  expect(held.querySelector("svg")).not.toBeNull();

  fireEvent.pointerMove(layer(), { ...pointer, clientX: 400, clientY: 400 });
  expect(offset()).toEqual([400 - CELL / 2, 400 - CELL / 2]);
  fireEvent.pointerMove(layer(), { ...pointer, clientX: 5000, clientY: -5000 });
  expect(offset()).toEqual([SIDE - CELL, 0]);
  fireEvent.pointerMove(layer(), { ...pointer, clientX: -5000, clientY: 5000 });
  expect(offset()).toEqual([0, SIDE - CELL]);

  expect(vi.mocked(Chessboard).mock.calls.length).toBe(rendered);
  expect(copy()).toBe(held);
});

test("only the cells of the player's pieces refuse the browser's scrolling, and the layer selects no text", () => {
  show();

  const touch = (square: string) =>
    document.querySelector(`[data-tap="${square}"]`)!.className;
  expect(touch("e2")).toContain("touch-none");
  expect(touch("a1")).toContain("touch-none");
  for (const square of ["e4", "e7", "h8", "d5"]) {
    expect(touch(square)).toContain("touch-manipulation");
    expect(touch(square)).not.toContain("touch-none");
  }
  expect(layer().className).toContain("select-none");
});

test("the piece stays on its target while the check is pending, and goes back when it ends", () => {
  const { onMove, pend } = show();

  drag("e2", "e4");
  expect(placement()).toBe(START_PLACEMENT);
  pend(true);
  expect(placement()).toBe("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR");
  expect(lastOptions().showAnimations).toBe(false);
  pend(false);

  expect(placement()).toBe(START_PLACEMENT);
  pend(true);
  expect(placement()).toBe(START_PLACEMENT);
  expect(onMove).toHaveBeenCalledOnce();
});

test("a tapped move stays on its target while the check is pending, too", () => {
  const { pend } = show();

  click("g1");
  click("f3");
  pend(true);

  expect(placement()).toBe("rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R");
});

test("a promotion stays on the last rank as a queen while the check is pending", () => {
  const { pend } = show(PROMOTING);

  drag("a7", "a8");
  pend(true);

  expect(placement()).toBe("Q7/7k/8/8/8/8/8/K7");
});
