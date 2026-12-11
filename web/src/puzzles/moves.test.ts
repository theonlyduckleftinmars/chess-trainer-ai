import { Chess } from "chess.js";
import { expect, test } from "vitest";
import {
  afterMove,
  analyse,
  marksFor,
  targetMove,
  withoutPiece,
} from "./moves";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const TWO_TAKERS = "4k3/8/8/8/2p5/1P6/8/4KB2 w - - 0 1";
const PROMOTING = "8/P6k/8/8/8/8/8/K7 w - - 0 1";
const CASTLING = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1";
const EN_PASSANT = "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1";
const GIVES_CHECK = "4k3/8/8/8/8/8/8/R3K3 w - - 0 1";

const texts = (fen: string) => analyse(fen).candidates.map((c) => c.text);

test("lists exactly the legal moves, in UCI", () => {
  const legal = new Chess(START)
    .moves({ verbose: true })
    .map((move) => move.from + move.to);

  const { candidates } = analyse(START);

  expect(candidates.map((c) => c.uci).sort()).toEqual(legal.sort());
  expect(candidates).toHaveLength(20);
});

test("lists no move for a side that has none", () => {
  expect(analyse("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1").candidates).toEqual([]);
});

test("names the moving piece in words, pawns too", () => {
  expect(texts(START)).toContain("Knight g1 to f3 (Nf3)");
  expect(texts(START)).toContain("Pawn e2 to e4 (e4)");
  for (const text of texts(START)) {
    expect(text).toMatch(/^(King|Queen|Rook|Bishop|Knight|Pawn) [a-h][1-8] /);
  }
});

test("tells a bishop's capture from a pawn's by its words, with the case ignored", () => {
  const taken = texts(TWO_TAKERS).filter((text) => text.includes("takes c4"));

  expect(taken.map((text) => text.toLowerCase())).toEqual([
    "bishop f1 takes c4 (bxc4)",
    "pawn b3 takes c4 (bxc4)",
  ]);
  expect(new Set(taken.map((text) => text.toLowerCase())).size).toBe(2);
});

test("gives every legal move its own words", () => {
  for (const fen of [START, TWO_TAKERS, PROMOTING, CASTLING, EN_PASSANT]) {
    const all = texts(fen).map((text) => text.toLowerCase());
    expect(new Set(all).size).toBe(all.length);
  }
});

test("says castling and en passant in words", () => {
  expect(texts(CASTLING)).toContain("King e1 castles kingside to g1 (O-O)");
  expect(texts(CASTLING)).toContain("King e1 castles queenside to c1 (O-O-O)");
  expect(texts(EN_PASSANT)).toContain("Pawn e5 takes en passant on d6 (exd6)");
});

test("lists every promotion, queen first, in words", () => {
  const { candidates } = analyse(PROMOTING);

  expect(
    candidates.filter((c) => c.from === "a7").map((c) => [c.uci, c.text]),
  ).toEqual([
    ["a7a8q", "Pawn a7 to a8, promotes to queen (a8=Q)"],
    ["a7a8r", "Pawn a7 to a8, promotes to rook (a8=R)"],
    ["a7a8b", "Pawn a7 to a8, promotes to bishop (a8=B)"],
    ["a7a8n", "Pawn a7 to a8, promotes to knight (a8=N)"],
  ]);
});

test("does not say which moves give check or mate", () => {
  const all = texts(GIVES_CHECK).join(" ");

  expect(all).toContain("Rook a1 to a8 (Ra8)");
  expect(all).not.toMatch(/[+#]|check|mate/i);
});

test("knows which squares hold the side to move's pieces", () => {
  const { own } = analyse(START);

  expect(own.has("e2")).toBe(true);
  expect(own.has("e7")).toBe(false);
  expect(own.has("e4")).toBe(false);
  expect(own.size).toBe(16);
  expect(own.get("e2")).toBe("wP");
  expect(own.get("g1")).toBe("wN");
  expect(own.get("d1")).toBe("wQ");
  expect(analyse("4k3/8/8/8/8/8/8/4K3 b - - 0 1").own.get("e8")).toBe("bK");
});

test("shows the board after a move, and the board without a lifted piece", () => {
  const move = targetMove(analyse(START).candidates, "e2", "e4")!;

  expect(afterMove(START, move).split(" ")[0]).toBe(
    "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR",
  );
  expect(withoutPiece(START, "e2").split(" ")[0]).toBe(
    "rnbqkbnr/pppppppp/8/8/8/8/PPPP1PPP/RNBQKBNR",
  );
  expect(withoutPiece(START, "e4").split(" ")[0]).toBe(START.split(" ")[0]);
});

test("shows a promotion as the piece chosen, and lets a king be lifted", () => {
  const move = targetMove(analyse(PROMOTING).candidates, "a7", "a8")!;

  expect(afterMove(PROMOTING, move).split(" ")[0]).toBe("Q7/7k/8/8/8/8/8/K7");
  expect(withoutPiece(PROMOTING, "a1").split(" ")[0]).toBe("8/P6k/8/8/8/8/8/8");
});

test("marks the selected piece, its targets and the hint, and calls a capture a capture", () => {
  const { candidates } = analyse(TWO_TAKERS);

  expect(marksFor(candidates, "f1", "e1")).toEqual({
    e1: "hint",
    f1: "select",
    e2: "target",
    d3: "target",
    c4: "capture",
    g2: "target",
    h3: "target",
  });
  expect(marksFor(candidates, null, null)).toEqual({});
  expect(marksFor(candidates, null, "e4")).toEqual({ e4: "hint" });
});

test("sends a promotion tapped on the board as a queen", () => {
  const { candidates } = analyse(PROMOTING);

  expect(targetMove(candidates, "a7", "a8")?.uci).toBe("a7a8q");
  expect(targetMove(candidates, "a7", "a6")).toBeUndefined();
});
