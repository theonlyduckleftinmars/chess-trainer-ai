import { expect, test } from "vitest";
import { LINES } from "./lines";
import { describeSquare, framesOf, ownsPiece } from "./position";

const italian = LINES[0]!;

test("there is one frame for the start and one after each ply", () => {
  const frames = framesOf(italian);

  expect(frames).toHaveLength(italian.moves.length + 1);
  expect(Object.keys(frames[0]!)).toHaveLength(32);
  expect(frames[0]!.e1).toBe("wK");
  expect(frames[0]!.d8).toBe("bQ");
});

test("each move shows in the next frame, and the old square is empty", () => {
  const frames = framesOf(italian);

  expect(frames[1]!.e2).toBeUndefined();
  expect(frames[1]!.e4).toBe("wP");
  expect(frames[2]!.e5).toBe("bP");
  expect(frames[3]!.f3).toBe("wN");
});

test("a capture removes the piece that stood there", () => {
  const frames = framesOf(italian);

  expect(frames[9]!.d4).toBe("wP");
  expect(frames[10]!.d4).toBe("bP");
  expect(Object.keys(frames[10]!)).toHaveLength(31);
});

test("castling moves the rook too", () => {
  const ruyLopez = LINES.find((line) => line.name === "Ruy Lopez")!;
  const at = ruyLopez.moves.findIndex(({ san }) => san === "O-O") + 1;

  const frame = framesOf(ruyLopez)[at]!;

  expect(frame.g1).toBe("wK");
  expect(frame.f1).toBe("wR");
  expect(frame.e1).toBeUndefined();
  expect(frame.h1).toBeUndefined();
});

test("a square is named for what stands on it, with no coordinate", () => {
  expect(describeSquare("wN", false)).toBe("White knight");
  expect(describeSquare("bQ", false)).toBe("Black queen");
  expect(describeSquare("wP", true)).toBe("White pawn, picked");
  expect(describeSquare(undefined, false)).toBe("Empty square");
  for (const code of ["wP", "wN", "wB", "wR", "wQ", "wK", "bK"]) {
    expect(describeSquare(code, false)).not.toMatch(/[a-h][1-8]/);
  }
});

test("you own the pieces of your colour", () => {
  expect(ownsPiece("wP", "white")).toBe(true);
  expect(ownsPiece("wP", "black")).toBe(false);
  expect(ownsPiece("bR", "black")).toBe(true);
  expect(ownsPiece(undefined, "white")).toBe(false);
});
