import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { prefersReducedMotion } from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";
import { positionAt, tickPositions, WinningChances } from "./WinningChances";

const WIDTH = 624;
const PLOT_LEFT = 48;
const PLOT_RIGHT = WIDTH - 12;

test.each([
  ["on the left edge of the plot", PLOT_LEFT, WIDTH, 69, 0],
  ["on the right edge of the plot", PLOT_RIGHT, WIDTH, 69, 69],
  ["halfway", (PLOT_LEFT + PLOT_RIGHT) / 2, WIDTH, 68, 34],
  ["on the axis labels, left of the plot", 10, WIDTH, 69, 0],
  ["in the margin, right of the plot", WIDTH - 2, WIDTH, 69, 69],
  ["before the graph", -30, WIDTH, 69, 0],
  ["after the graph", WIDTH + 30, WIDTH, 69, 69],
  ["on a game with a single position", 300, WIDTH, 0, 0],
  ["on a graph with no room for a plot", 20, 40, 69, 0],
  ["on a graph with no size", 0, 0, 69, 0],
])(
  "a click %s lands on the right position",
  (_, offset, width, last, expected) => {
    expect(positionAt(offset, width, last)).toBe(expected);
  },
);

test("a click or a tap on the graph moves to the position under it, and not to an earlier one", () => {
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
    left: 100,
    width: WIDTH,
  } as DOMRect);
  const onSelect = vi.fn();
  render(
    <WinningChances
      chances={reviewedGame.win_chances}
      mistakes={reviewedGame.flagged}
      position={8}
      onSelect={onSelect}
    />,
  );
  const graph = screen.getByRole("img", { name: /^Your winning chances/ });

  fireEvent.click(graph, { clientX: 100 + PLOT_LEFT });
  fireEvent.click(graph, { clientX: 100 + PLOT_RIGHT });
  fireEvent.click(graph, { clientX: 100 + (PLOT_LEFT + PLOT_RIGHT) / 2 });

  expect(onSelect.mock.calls).toEqual([[0], [69], [35]]);
});

test("is one image named for the whole game, with nothing in it to focus", () => {
  render(
    <WinningChances
      chances={reviewedGame.win_chances}
      mistakes={reviewedGame.flagged}
      position={8}
      onSelect={() => undefined}
    />,
  );

  const graph = screen.getByRole("img", { name: /^Your winning chances/ });
  expect(graph.querySelector("[role=application]")).toBeNull();
  expect(graph.querySelector("[tabindex='0']")).toBeNull();
});

test("a click on a phone reads the narrower axis column", () => {
  expect(positionAt(40, WIDTH, 69, 40)).toBe(0);
  expect(positionAt(WIDTH - 12, WIDTH, 69, 40)).toBe(69);
  expect(positionAt(40 + (WIDTH - 52) / 2, WIDTH, 68, 40)).toBe(34);
});

test("ticks the first position, every flagged move's position and the last, once and in order", () => {
  const flagged = (halfMove: number) =>
    ({ ...reviewedGame.flagged[0], half_move: halfMove }) as never;

  expect(tickPositions([flagged(21), flagged(1)], 33)).toEqual([0, 20, 33]);
  expect(tickPositions([flagged(35), flagged(7)], 34)).toEqual([0, 6, 34]);
  expect(tickPositions([], 0)).toEqual([0]);
});

test("is drawn with a shape for each flagged move: a diamond for a blunder, a disc for a mistake and a ring for an inaccuracy, and no mark letters", () => {
  const { container } = render(
    <WinningChances
      chances={reviewedGame.win_chances}
      mistakes={reviewedGame.flagged}
      position={8}
      onSelect={() => undefined}
    />,
  );

  const counts = (shape: string) =>
    container.querySelectorAll(`[data-shape='${shape}']`).length;
  expect(counts("diamond")).toBe(
    reviewedGame.flagged.filter((m) => m.severity === "blunder").length,
  );
  expect(counts("disc")).toBe(
    reviewedGame.flagged.filter((m) => m.severity === "mistake").length,
  );
  expect(counts("ring")).toBe(
    reviewedGame.flagged.filter((m) => m.severity === "inaccuracy").length,
  );
  expect(
    container.querySelectorAll(".recharts-reference-dot text"),
  ).toHaveLength(0);
});

test("puts the current-move marker at the position's share of the plot, and moves it at once with the position when motion is reduced", () => {
  prefersReducedMotion(true);
  const show = (position: number) => (
    <WinningChances
      chances={reviewedGame.win_chances}
      mistakes={reviewedGame.flagged}
      position={position}
      onSelect={() => undefined}
    />
  );
  const { container, rerender } = render(show(0));
  const marker = () =>
    container.querySelector<HTMLElement>("[data-current-marker]");

  expect(marker()?.style.left).toBe("0%");
  rerender(show(69));
  expect(marker()?.style.left).toBe("100%");
  rerender(show(23));
  expect(marker()?.style.left).toBe("33.3333%");
});

test("starts the current-move marker in place, ready to slide, when motion is allowed", () => {
  prefersReducedMotion(false);
  const { container } = render(
    <WinningChances
      chances={reviewedGame.win_chances}
      mistakes={reviewedGame.flagged}
      position={23}
      onSelect={() => undefined}
    />,
  );

  expect(
    container.querySelector<HTMLElement>("[data-current-marker]")?.style.left,
  ).toBe("33.3333%");
});
