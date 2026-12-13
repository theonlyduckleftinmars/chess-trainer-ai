import { render, screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { MotionProvider } from "@/lib/MotionProvider";
import { Progress } from "./Progress";

function show(index: number, solved: readonly number[], focus = false) {
  return render(
    <MotionProvider>
      <Progress index={index} total={5} solved={solved} focus={focus} />
    </MotionProvider>,
  );
}

const bar = () =>
  screen.getByRole("progressbar", { name: "Puzzles in this set" });
const segments = () =>
  [...bar().children].map((segment) => segment.getAttribute("data-segment"));

test("the bar says how many are solved out of the batch, and where the player is, in words", () => {
  show(1, [0]);

  expect(bar().getAttribute("aria-valuemin")).toBe("0");
  expect(bar().getAttribute("aria-valuemax")).toBe("5");
  expect(bar().getAttribute("aria-valuenow")).toBe("1");
  expect(bar().getAttribute("aria-valuetext")).toBe("Puzzle 2 of 5, 1 solved");
  expect(screen.getByText(/solved in this set$/).textContent).toBe(
    "1 solved in this set",
  );
});

test("with nothing solved yet the spoken value says so", () => {
  show(0, []);

  expect(bar().getAttribute("aria-valuenow")).toBe("0");
  expect(bar().getAttribute("aria-valuetext")).toBe(
    "Puzzle 1 of 5, none solved yet",
  );
});

test("one segment a puzzle: a solved one is full, the one in play is ringed, a skipped one stays empty", () => {
  show(2, [0]);

  expect(segments()).toEqual(["solved", "open", "current", "open", "open"]);
});

test("the current puzzle's heading is the label, and it takes the focus when asked", async () => {
  show(1, [], true);

  const heading = screen.getByRole("heading", {
    level: 2,
    name: "Puzzle 2 of 5",
  });
  await waitFor(() => expect(document.activeElement).toBe(heading));
});

test("the heading does not take the focus unasked", () => {
  show(0, []);

  expect(document.activeElement).toBe(document.body);
});

test("the bar is never a tab stop", () => {
  show(0, [0]);

  expect(bar().tabIndex).toBe(-1);
});
