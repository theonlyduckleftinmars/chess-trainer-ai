import { readFile } from "node:fs/promises";
import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { Board } from "./Board";
import { FlagStamp } from "./FlagStamp";
import type { BoardView } from "./position";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const flagged: BoardView = {
  fen: START,
  played: { from: "g1", to: "f3" },
  better: null,
  human: null,
  flag: "blunder",
};

test.each([
  ["blunder", "??", "fill-stamp-blunder", "fill-stamp-ink"],
  ["mistake", "?", "fill-stamp-mistake", "fill-stamp-ink"],
  ["inaccuracy", "?!", "fill-stamp-inaccuracy", "fill-stamp-inaccuracy-ink"],
] as const)(
  "stamps a %s with %s on a %s disc, in %s",
  (severity, mark, disc, ink) => {
    const { container } = render(
      <FlagStamp square="f3" severity={severity} orientation="white" />,
    );

    const stamp = container.querySelector(`[data-stamp="${severity}"]`);
    expect(stamp?.querySelector("text")?.textContent).toBe(mark);
    expect(stamp?.querySelector("text")?.getAttribute("class")).toContain(ink);
    expect(stamp?.querySelector("circle")?.getAttribute("class")).toContain(
      `${disc} stroke-stamp-ring`,
    );
  },
);

test.each([
  ["white", "f3", { gridColumn: "6", gridRow: "6" }],
  ["white", "a8", { gridColumn: "1", gridRow: "1" }],
  ["black", "f3", { gridColumn: "3", gridRow: "3" }],
  ["black", "a8", { gridColumn: "8", gridRow: "8" }],
] as const)(
  "puts the stamp on the cell of the square, seen from %s's side, for %s",
  (orientation, square, cell) => {
    const { container } = render(
      <FlagStamp
        square={square}
        severity="mistake"
        orientation={orientation}
      />,
    );

    const holder = container.querySelector<HTMLElement>("[data-stamp-square]");
    expect(holder?.dataset.stampSquare).toBe(square);
    expect(holder?.style.gridColumn).toBe(cell.gridColumn);
    expect(holder?.style.gridRow).toBe(cell.gridRow);
  },
);

test("is hidden from screen readers and from the pointer", () => {
  const { container } = render(
    <FlagStamp square="f3" severity="blunder" orientation="white" />,
  );

  const layer = container.firstElementChild;
  expect(layer?.getAttribute("aria-hidden")).toBe("true");
  expect(layer?.className).toContain("pointer-events-none");
});

test("is drawn on the destination square of the flagged move, inside the board image", () => {
  const { container } = render(
    <Board view={flagged} label="x" caption="x" orientation="white" />,
  );

  const stamps = container.querySelectorAll("[data-stamp]");
  expect(stamps).toHaveLength(1);
  expect(stamps[0].closest("[role=img]")).not.toBeNull();
  expect(
    stamps[0].closest("[data-stamp-square]")?.getAttribute("data-stamp-square"),
  ).toBe("f3");
});

test.each([
  ["no flag", { ...flagged, flag: undefined }],
  ["no played move", { ...flagged, played: null }],
])("draws no stamp for a board with %s", (_, view) => {
  const { container } = render(
    <Board view={view} label="x" caption="x" orientation="white" />,
  );

  expect(container.querySelector("[data-stamp]")).toBeNull();
});

test("takes every stamp colour from a token that index.css defines and maps to a utility", async () => {
  const css = await readFile("src/index.css", "utf8");

  for (const name of [
    "stamp-blunder",
    "stamp-mistake",
    "stamp-inaccuracy",
    "stamp-ink",
    "stamp-inaccuracy-ink",
    "stamp-ring",
  ]) {
    expect(css).toContain(`--${name}:`);
    expect(css).toContain(`--color-${name}: var(--${name});`);
  }
});
