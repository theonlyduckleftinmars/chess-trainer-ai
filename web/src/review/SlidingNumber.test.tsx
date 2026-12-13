import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { prefersReducedMotion } from "@/test/reviewServer";
import { SlidingNumber } from "./SlidingNumber";

const columns = (container: HTMLElement) =>
  container.querySelectorAll("[aria-hidden='true']");

test("swaps the figure at once when motion is reduced, with nothing to roll", () => {
  prefersReducedMotion(true);
  const { container, rerender } = render(<SlidingNumber value={54.2} />);

  expect(container.textContent).toBe("54");
  expect(columns(container)).toHaveLength(0);

  rerender(<SlidingNumber value={23} />);

  expect(container.textContent).toBe("23");
});

test("rolls a column for each digit, and reads as the plain number", () => {
  prefersReducedMotion(false);
  const { container } = render(<SlidingNumber value={23.4} />);

  expect(columns(container)).toHaveLength(2);
  expect(container.querySelector(".sr-only")?.textContent).toBe("23");
  const rolled = [...container.querySelectorAll<HTMLElement>(".grid")];
  expect(rolled.map((column) => column.style.transform)).toEqual([
    "translateY(-2em)",
    "translateY(-3em)",
  ]);
});

test.each([
  [100, 3],
  [7, 1],
  [0, 1],
])("a figure of %s has %i columns", (value, count) => {
  prefersReducedMotion(false);
  const { container } = render(<SlidingNumber value={value} />);

  expect(columns(container)).toHaveLength(count);
  expect(container.querySelector(".sr-only")?.textContent).toBe(String(value));
});
