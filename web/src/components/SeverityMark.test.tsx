import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Severity } from "@/lib/vocab";
import { SeverityMark, severityShape } from "./SeverityMark";

const SEVERITIES: readonly Severity[] = ["inaccuracy", "mistake", "blunder"];
const MARKS = { inaccuracy: "?!", mistake: "?", blunder: "??" } as const;
const WORDS = {
  inaccuracy: "Inaccuracy",
  mistake: "Mistake",
  blunder: "Blunder",
} as const;

test.each(SEVERITIES)(
  "a %s is always a shape, a mark and a word, in that order",
  (severity) => {
    const { container } = render(<SeverityMark severity={severity} />);

    const root = container.firstElementChild as HTMLElement;
    const [drawn, word] = [...root.children] as HTMLElement[];
    expect(drawn.getAttribute("aria-hidden")).toBe("true");
    expect(drawn.querySelector("svg")?.getAttribute("data-shape")).toBe(
      severityShape[severity],
    );
    expect(drawn.textContent).toBe(MARKS[severity]);
    expect(word.textContent).toBe(WORDS[severity]);
    expect(root.textContent).toBe(`${MARKS[severity]}${WORDS[severity]}`);
  },
);

test("the three severities have three different shapes", () => {
  expect(new Set(Object.values(severityShape)).size).toBe(3);
});

test("a word that is only for screen readers is still in the page, so the shape and mark never stand alone", () => {
  render(<SeverityMark severity="mistake" hideWord />);

  const word = screen.getByText("Mistake");
  expect(word.className).toContain("sr-only");
  expect(word.textContent).toBe(" Mistake");
});

test("a count can take the place of the word, and the shape and mark stay", () => {
  const { container } = render(
    <SeverityMark severity="blunder" word="3 blunders" />,
  );

  expect(container.querySelector("svg[data-shape='diamond']")).not.toBeNull();
  expect(container.textContent).toBe("??3 blunders");
});

test("the mark is set in mono and never wraps", () => {
  const { container } = render(<SeverityMark severity="blunder" />);

  const mark = container.querySelector("[aria-hidden] > span") as HTMLElement;
  expect(mark.className).toContain("font-mono");
  expect(container.firstElementChild?.className).toContain("whitespace-nowrap");
});

test("each severity has its own colour for the shape and the mark, and a shape on the current move takes the text colour instead", () => {
  const { container, rerender } = render(<SeverityMark severity="blunder" />);
  const shape = () => container.querySelector("svg")?.getAttribute("class");
  expect(shape()).toContain("fill-coral");

  rerender(<SeverityMark severity="mistake" />);
  expect(shape()).toContain("fill-orange");

  rerender(<SeverityMark severity="inaccuracy" />);
  expect(shape()).toContain("stroke-sun-ring");

  rerender(<SeverityMark severity="inaccuracy" inherit />);
  expect(shape()).toContain("stroke-current");
});

test("a dense mark may wrap its word, but its shape and mark stay together and are never hidden", () => {
  const { container } = render(<SeverityMark severity="blunder" dense />);

  expect(container.firstElementChild?.className).not.toContain(
    "whitespace-nowrap",
  );
  const mark = container.querySelector("[aria-hidden] > span") as HTMLElement;
  expect(mark.className).not.toMatch(/\bhidden\b/);
  expect(mark.parentElement?.className).toContain("whitespace-nowrap");
  expect(mark.textContent).toBe("??");
});
