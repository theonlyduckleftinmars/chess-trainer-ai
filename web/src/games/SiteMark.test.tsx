import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { SiteMark, SiteTile } from "./SiteMark";

test.each(["lichess", "chesscom"] as const)(
  "the %s mark is a drawn path that assistive technology skips",
  (site) => {
    const { container } = render(<SiteMark site={site} />);

    const mark = container.querySelector("svg");
    expect(mark?.getAttribute("aria-hidden")).toBe("true");
    expect(mark?.getAttribute("data-site")).toBe(site);
    expect(mark?.getAttribute("viewBox")).toBe("0 0 24 24");
    expect(
      mark?.querySelector("path")?.getAttribute("d")?.length,
    ).toBeGreaterThan(200);
    expect(container.querySelector("img")).toBeNull();
  },
);

test("the two sites draw different marks, in different fills", () => {
  const { container } = render(
    <>
      <SiteMark site="lichess" />
      <SiteMark site="chesscom" />
    </>,
  );

  const [lichess, chesscom] = [...container.querySelectorAll("svg")];
  expect(lichess.querySelector("path")?.getAttribute("d")).not.toBe(
    chesscom.querySelector("path")?.getAttribute("d"),
  );
  expect(lichess.classList.contains("fill-ink")).toBe(true);
  expect(chesscom.classList.contains("fill-chesscom")).toBe(true);
});

test("the tile holds the mark at 16 pixels on a white square that assistive technology skips", () => {
  const { container } = render(<SiteTile site="lichess" />);

  const tile = container.firstElementChild;
  expect(tile?.getAttribute("aria-hidden")).toBe("true");
  expect(tile?.classList.contains("bg-piece-white")).toBe(true);
  expect(tile?.querySelector("svg")?.getAttribute("width")).toBe("16");
});
