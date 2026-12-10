import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { SideMark } from "./SideMark";

test("the marks fill with the white and black piece tokens, whatever the scheme, and are hidden from screen readers", () => {
  const { container } = render(
    <>
      <SideMark black={false} />
      <SideMark black />
    </>,
  );

  const [white, black] = Array.from(container.querySelectorAll("span"));
  expect(white.className).toContain("bg-piece-white");
  expect(white.className).not.toContain("bg-piece-black");
  expect(black.className).toContain("bg-piece-black");
  expect(black.className).not.toContain("bg-piece-white");
  for (const mark of [white, black]) {
    expect(mark.getAttribute("aria-hidden")).toBe("true");
    expect(mark.className).toContain("border-current");
  }
});
