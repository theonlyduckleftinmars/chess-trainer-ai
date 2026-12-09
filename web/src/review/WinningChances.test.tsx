import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { reviewedGame } from "@/test/reviewedGame";
import { positionAt, WinningChances } from "./WinningChances";

const WIDTH = 624;
const PLOT_LEFT = 44;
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
