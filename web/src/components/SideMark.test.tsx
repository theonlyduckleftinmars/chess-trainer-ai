import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { SideMark } from "./SideMark";

function mark(side: "white" | "black") {
  const { container } = render(<SideMark side={side} />);
  return container.firstElementChild as HTMLElement;
}

test("a side mark is decoration, so assistive technology skips it", () => {
  expect(mark("white").getAttribute("aria-hidden")).toBe("true");
});

test("the white mark and the black mark fill from the piece tokens", () => {
  expect(mark("white").className).toContain("bg-piece-white");
  expect(mark("black").className).toContain("bg-piece-black");
});

test("the mark never fills from the text colour, which flips in dark mode", () => {
  expect(mark("white").className).not.toContain("bg-current");
  expect(mark("black").className).not.toContain("bg-current");
});
