import { Chess } from "chess.js";
import { expect, test } from "vitest";
import { KINDS, kindOf, type KindId } from "../mastery";
import { LINES } from "./lines";

function replay(moves: (typeof LINES)[number]["moves"]) {
  const chess = new Chess();
  return moves.map(({ from, to }) => {
    const move = chess.move({ from, to });
    return { move, mate: chess.isCheckmate() };
  });
}

test("there are 20 to 40 lines of 8 to 12 plies, each with a name of its own", () => {
  expect(LINES.length).toBeGreaterThanOrEqual(20);
  expect(LINES.length).toBeLessThanOrEqual(40);
  for (const line of LINES) {
    expect(line.moves.length).toBeGreaterThanOrEqual(8);
    expect(line.moves.length).toBeLessThanOrEqual(12);
  }
  expect(new Set(LINES.map((line) => line.name)).size).toBe(LINES.length);
});

test.each(LINES.map((line) => [line.name, line] as const))(
  "%s replays in chess.js with every move legal and every SAN exactly as chess.js writes it",
  (_name, line) => {
    const played = replay(line.moves);

    expect(played.map(({ move }) => move.san)).toEqual(
      line.moves.map(({ san }) => san),
    );
    expect(played.map(({ move }) => move.from + move.to)).toEqual(
      line.moves.map(({ from, to }) => from + to),
    );
    expect(played.every(({ move }) => move.promotion === undefined)).toBe(true);
  },
);

test.each(LINES.map((line) => [line.name, line] as const))(
  "%s tags each move with the kind chess.js's own flags give it",
  (_name, line) => {
    replay(line.moves).forEach(({ move }) => {
      const expected: KindId =
        move.isKingsideCastle() || move.isQueensideCastle()
          ? "castle"
          : move.san.includes("+") || move.san.includes("#")
            ? "check"
            : move.isCapture()
              ? "capture"
              : move.piece === "p"
                ? "pawn"
                : "piece";

      expect(kindOf(move.san)).toBe(expected);
    });
  },
);

test("each side gets at least three moves of every kind, so every kind can be practised from either side", () => {
  for (const side of [0, 1]) {
    const counts = Object.fromEntries(KINDS.map(({ id }) => [id, 0]));
    for (const line of LINES) {
      line.moves.forEach(({ san }, ply) => {
        if (ply % 2 === side) counts[kindOf(san)]! += 1;
      });
    }
    for (const { id } of KINDS) {
      expect(
        counts[id],
        `${side === 0 ? "White" : "Black"} ${id}`,
      ).toBeGreaterThanOrEqual(3);
    }
  }
});

test("castling goes both ways", () => {
  const sans = LINES.flatMap((line) => line.moves.map(({ san }) => san));

  expect(sans).toContain("O-O");
  expect(sans).toContain("O-O-O");
});

test("no line ends the game early, so every line can be played to its last ply", () => {
  for (const line of LINES) {
    expect(replay(line.moves).some(({ mate }) => mate)).toBe(false);
  }
});
