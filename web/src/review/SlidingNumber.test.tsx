import { render, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { MotionProvider } from "@/lib/MotionProvider";
import { prefersReducedMotion } from "@/test/reviewServer";
import { SlidingNumber } from "./SlidingNumber";

const columns = (container: HTMLElement) =>
  container.querySelectorAll("[aria-hidden='true']");

const shown = (value: number) => (
  <MotionProvider>
    <SlidingNumber value={value} />
  </MotionProvider>
);

test("swaps the figure at once when motion is reduced, with nothing to roll", () => {
  prefersReducedMotion(true);
  const { container, rerender } = render(shown(54.2));

  expect(container.textContent).toBe("54");
  expect(columns(container)).toHaveLength(0);

  rerender(shown(23));

  expect(container.textContent).toBe("23");
});

test("shows the plain figure until Motion has loaded, so a failed load can never leave a stale one", () => {
  prefersReducedMotion(false);
  const { container } = render(<SlidingNumber value={23.4} />);

  expect(container.textContent).toBe("23");
  expect(columns(container)).toHaveLength(0);
});

test("rolls a column for each digit, and reads as the plain number", async () => {
  prefersReducedMotion(false);
  const { container } = render(shown(23.4));

  await waitFor(() => expect(columns(container)).toHaveLength(2));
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
])("a figure of %s has %i columns", async (value, count) => {
  prefersReducedMotion(false);
  const { container } = render(shown(value));

  await waitFor(() => expect(columns(container)).toHaveLength(count));
  expect(container.querySelector(".sr-only")?.textContent).toBe(String(value));
});
