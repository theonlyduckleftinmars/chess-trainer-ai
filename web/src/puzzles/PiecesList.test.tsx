import { render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { AFTER_E4, ITALIAN } from "@/test/puzzlesServer";
import { PiecesList, piecesIn } from "./PiecesList";

test("lists each side's pieces by type and square, kings first and pawns last", () => {
  expect(piecesIn(ITALIAN, "w")).toEqual([
    "king e1",
    "queen d1",
    "rooks a1, h1",
    "bishops c1, c4",
    "knights b1, f3",
    "pawns a2, b2, c2, d2, e4, f2, g2, h2",
  ]);
  expect(piecesIn("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "b")).toEqual(["king e8"]);
});

test("is a closed disclosure named Pieces on the board, with both sides in words", () => {
  const { container } = render(<PiecesList fen={AFTER_E4} />);

  const details = container.querySelector("details");
  expect(details?.open).toBe(false);
  expect(screen.getByText("Pieces on the board")).toBeDefined();
  const items = within(screen.getByRole("list", { hidden: true })).getAllByRole(
    "listitem",
    { hidden: true },
  );
  expect(items.map((item) => item.textContent)).toEqual([
    "White: king e1; queen d1; rooks a1, h1; bishops c1, f1; knights b1, g1; pawns a2, b2, c2, d2, e4, f2, g2, h2.",
    "Black: king e8; queen d8; rooks a8, h8; bishops c8, f8; knights b8, g8; pawns a7, b7, c7, d7, e7, f7, g7, h7.",
  ]);
});
