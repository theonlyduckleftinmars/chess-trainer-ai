import { fireEvent, screen } from "@testing-library/react";
import { Chessboard } from "react-chessboard";
import { expect, test, vi } from "vitest";
import { openPuzzles, puzzlesBackend } from "@/test/puzzlesServer";

vi.mock("react-chessboard", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-chessboard")>();
  return { ...actual, Chessboard: vi.fn(actual.Chessboard) };
});

function markedSquares() {
  const calls = vi.mocked(Chessboard).mock.calls;
  return Object.keys(calls[calls.length - 1][0].options?.squareStyles ?? {});
}

const hint = () =>
  fireEvent.click(screen.getByRole("button", { name: /^Hint:/ }));

test("the board marks no square for the hint until the second hint, which marks the piece's square", async () => {
  puzzlesBackend();
  await openPuzzles();
  expect(markedSquares()).toEqual([]);

  hint();
  expect(screen.getByText(/^Hint 1:/)).toBeDefined();
  expect(markedSquares()).toEqual([]);

  hint();
  expect(screen.getByText(/^Hint 2:/)).toBeDefined();
  expect(markedSquares()).toEqual(["d2"]);
});
