import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { SiteTile } from "./SiteTile";

test.each([
  ["lichess", "text-board-ink"],
  ["chesscom", "text-chesscom"],
] as const)(
  "the %s tile holds the shared mark at 16 pixels on a white square, tinted with a colour that does not follow the theme",
  (site, tint) => {
    const { container } = render(<SiteTile site={site} />);

    const tile = container.firstElementChild;
    const mark = tile?.querySelector("svg");
    expect(tile?.getAttribute("aria-hidden")).toBe("true");
    expect(tile?.classList.contains("bg-piece-white")).toBe(true);
    expect(mark?.classList.contains("size-4")).toBe(true);
    expect(mark?.classList.contains(tint)).toBe(true);
    expect(mark?.getAttribute("fill")).toBe("currentColor");
    expect(container.querySelector("img")).toBeNull();
  },
);

test("the two sites draw different marks", () => {
  const { container } = render(
    <>
      <SiteTile site="lichess" />
      <SiteTile site="chesscom" />
    </>,
  );

  const [lichess, chesscom] = [...container.querySelectorAll("path")];
  expect(lichess.getAttribute("d")).not.toBe(chesscom.getAttribute("d"));
});
