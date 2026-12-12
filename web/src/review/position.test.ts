import { Chess } from "chess.js";
import { describe, expect, test } from "vitest";
import type { FlaggedMove } from "@/lib/endpoints";
import { reviewedGame as reviewed } from "@/test/reviewedGame";
import {
  boardView,
  clampPosition,
  currentMistake,
  keyRowsFor,
  lastPosition,
  nextMistake,
  openingPosition,
  playableMistakes,
  previousMistake,
  replay,
  severitiesIn,
} from "./position";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const squaresOf = (fen: string) => fen.split(" ")[0];

function sequence(ucis: string) {
  return replay(ucis.split(" "));
}

function aMistake(
  halfMove: number,
  overrides: Partial<FlaggedMove> = {},
): FlaggedMove {
  return {
    half_move: halfMove,
    move: "a2a3",
    best_move: "e2e4",
    severity: "mistake",
    chance_before: 60,
    chance_after: 40,
    explanation: "text",
    llm_explanation: null,
    human_moves: null,
    ...overrides,
  };
}

describe("replay", () => {
  test("plays a whole real game and ends on its mate", () => {
    const game = replay(reviewed.moves);

    expect(game.fens).toHaveLength(70);
    expect(game.sans).toHaveLength(69);
    expect(game.fens[0]).toBe(START);
    expect(game.sans.slice(0, 4)).toEqual(["e4", "e5", "Nf3", "Nc6"]);
    expect(game.sans.at(-1)).toBe("Qexg6#");
    expect(game.unplayed).toBe(0);
    expect(new Chess(game.fens[69]).isCheckmate()).toBe(true);
    expect(lastPosition(game)).toBe(69);
  });

  test("castles for White in a real game and for Black and on the queen side in others", () => {
    const real = replay(reviewed.moves);
    expect(real.sans[18]).toBe("O-O");
    expect(real.squares[18]).toEqual({ from: "e1", to: "g1" });

    const black = sequence("e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 d2d3 f8e7 c1e3 e8g8");
    expect(black.sans.at(-1)).toBe("O-O");
    expect(black.squares.at(-1)).toEqual({ from: "e8", to: "g8" });

    const queenSide = sequence(
      "d2d4 d7d5 b1c3 b8c6 c1f4 c8f5 d1d2 d8d7 e1c1 e8c8",
    );
    expect(queenSide.sans.slice(-2)).toEqual(["O-O-O", "O-O-O"]);
    expect(squaresOf(queenSide.fens.at(-1) ?? "")).toBe(
      "2kr1bnr/pppqpppp/2n5/3p1b2/3P1B2/2N5/PPPQPPPP/2KR1BNR",
    );
  });

  test("takes en passant and removes the captured pawn", () => {
    const game = sequence("e2e4 a7a6 e4e5 d7d5 e5d6");

    expect(game.sans.at(-1)).toBe("exd6");
    expect(squaresOf(game.fens.at(-1) ?? "")).toBe(
      "rnbqkbnr/1pp1pppp/p2P4/8/8/8/PPPP1PPP/RNBQKBNR",
    );
  });

  test("promotes in a real game and to a chosen piece when capturing", () => {
    expect(replay(reviewed.moves).sans[66]).toBe("g8=Q+");

    const knight = sequence("a2a4 b7b5 a4b5 a7a6 b5a6 c7c5 a6a7 c5c4 a7b8n");
    expect(knight.sans.at(-1)).toBe("axb8=N");
    expect(squaresOf(knight.fens.at(-1) ?? "")).toContain("rNbqkbnr");
    expect(knight.unplayed).toBe(0);
  });

  test("ends a game in checkmate and in stalemate", () => {
    const mate = sequence("f2f3 e7e5 g2g4 d8h4");
    expect(mate.sans.at(-1)).toBe("Qh4#");

    const stalemate = sequence(
      "e2e3 a7a5 d1h5 a8a6 h5a5 h7h5 a5c7 a6h6 h2h4 f7f6 c7d7 e8f7 d7b7 d8d3 b7b8 d3h7 b8c8 f7g6 c8e6",
    );
    expect(stalemate.unplayed).toBe(0);
    expect(new Chess(stalemate.fens.at(-1)).isStalemate()).toBe(true);
  });

  test("keeps the moves before one that cannot be played and counts the rest", () => {
    const game = sequence("e2e4 e7e5 e1e3 g1f3 b8c6");

    expect(game.sans).toEqual(["e4", "e5"]);
    expect(game.fens).toHaveLength(3);
    expect(game.unplayed).toBe(3);
  });

  test.each([
    ["an empty move", ""],
    ["text that is not a move", "hello"],
    ["a move in capitals", "E2E4"],
    ["a move with a stray promotion", "e2e4q"],
    ["a promotion without its piece", "a7a8"],
    ["a square off the board", "e2e9"],
    ["a move of the other side's piece", "e1e2"],
  ])("stops at %s without throwing", (_, move) => {
    const game = replay(["e2e4", move, "e7e5"]);

    expect(game.sans).toEqual(["e4"]);
    expect(game.unplayed).toBe(2);
  });

  test("starts a game with no moves, or with an unplayable first move, at the starting position", () => {
    expect(replay([]).fens).toEqual([START]);
    expect(replay([]).unplayed).toBe(0);
    expect(replay([""]).fens).toEqual([START]);
    expect(replay([""]).unplayed).toBe(1);
  });

  test("does not change the list it was given", () => {
    const moves = ["e2e4", "e7e5"];
    replay(moves);
    expect(moves).toEqual(["e2e4", "e7e5"]);
  });
});

describe("playableMistakes", () => {
  const game = sequence("e2e4 e7e5 g1f3 b8c6");

  test("drops what was never played and puts the rest in game order", () => {
    const found = playableMistakes(
      [aMistake(3), aMistake(9), aMistake(1)],
      game,
    );

    expect(found.map((m) => m.half_move)).toEqual([1, 3]);
  });

  test("keeps nothing when no move could be played", () => {
    expect(playableMistakes([aMistake(1)], replay(["nonsense"]))).toEqual([]);
  });
});

describe("opening and stepping", () => {
  const game = sequence("e2e4 e7e5 g1f3 b8c6");

  test("opens on the position before the first mistake", () => {
    expect(openingPosition([aMistake(3), aMistake(5)], game)).toBe(2);
  });

  test("opens on the starting position when the first move was the mistake", () => {
    expect(openingPosition([aMistake(1)], game)).toBe(0);
  });

  test("opens on the first move when there are no mistakes", () => {
    expect(openingPosition([], game)).toBe(1);
  });

  test("opens on the starting position when no move can be played", () => {
    expect(openingPosition([], replay([]))).toBe(0);
  });

  test("keeps a position inside the game", () => {
    expect(clampPosition(-1, game)).toBe(0);
    expect(clampPosition(2, game)).toBe(2);
    expect(clampPosition(5, game)).toBe(4);
  });
});

describe("moving between mistakes", () => {
  const mistakes = [aMistake(9), aMistake(15), aMistake(17)];

  test.each([
    [0, -1, 8, undefined],
    [7, -1, 8, undefined],
    [8, 0, 14, undefined],
    [9, 0, 14, 8],
    [13, 0, 14, 8],
    [14, 1, 16, 8],
    [15, 1, 16, 14],
    [16, 2, undefined, 14],
    [40, 2, undefined, 16],
  ])(
    "from position %i it is on mistake index %i, next at %s and previous at %s",
    (position, index, next, previous) => {
      expect(currentMistake(mistakes, position)).toBe(index);
      expect(nextMistake(mistakes, position)).toBe(next);
      expect(previousMistake(mistakes, position)).toBe(previous);
    },
  );

  test("two mistakes in a row are two stops, with the first one's aftermath between them", () => {
    const row = [aMistake(9), aMistake(11)];

    expect(nextMistake(row, 8)).toBe(10);
    expect(currentMistake(row, 9)).toBe(0);
    expect(previousMistake(row, 10)).toBe(8);
    expect(previousMistake(row, 9)).toBe(8);
    expect(nextMistake(row, 9)).toBe(10);
  });

  test("a mistake on the first move starts at position 0", () => {
    const first = [aMistake(1), aMistake(5)];

    expect(currentMistake(first, 0)).toBe(0);
    expect(previousMistake(first, 0)).toBeUndefined();
    expect(nextMistake(first, 0)).toBe(4);
  });

  test("has no current mistake with none flagged", () => {
    expect(currentMistake([], 3)).toBe(-1);
    expect(nextMistake([], 3)).toBeUndefined();
    expect(previousMistake([], 3)).toBeUndefined();
  });
});

describe("what the board shows", () => {
  const game = replay(reviewed.moves);
  const mistakes = playableMistakes(reviewed.flagged, game);

  test("shows the position before the mistake with the played squares and the better move", () => {
    const view = boardView(game, mistakes, 8);

    expect(view.fen).toBe(game.fens[8]);
    expect(view.played).toEqual({ from: "c3", to: "d5" });
    expect(view.better).toEqual({ from: "d2", to: "d4" });
  });

  test("marks the king's two squares when the mistake was castling", () => {
    const view = boardView(game, mistakes, 18);

    expect(view.played).toEqual({ from: "e1", to: "g1" });
    expect(view.better).toEqual({ from: "f3", to: "d4" });
  });

  test("shows the position after a move, and any other position, with nothing marked", () => {
    expect(boardView(game, mistakes, 9)).toEqual({
      fen: game.fens[9],
      played: null,
      better: null,
      human: null,
    });
    expect(boardView(game, mistakes, 3).played).toBeNull();
    expect(boardView(game, mistakes, 69).better).toBeNull();
  });

  test("starts a first-move mistake on the starting position", () => {
    const view = boardView(game, [aMistake(1, { best_move: "d2d4" })], 0);

    expect(view.fen).toBe(START);
    expect(view.played).toEqual({ from: "e2", to: "e4" });
    expect(view.better).toEqual({ from: "d2", to: "d4" });
  });

  test("marks a Black player's mistake on the position after White's move", () => {
    const black = sequence("e2e4 e7e5 g1f3");
    const view = boardView(black, [aMistake(2, { best_move: "g8f6" })], 1);

    expect(view.played).toEqual({ from: "e7", to: "e5" });
    expect(view.better).toEqual({ from: "g8", to: "f6" });
  });

  test.each([
    ["no better move", null],
    ["a better move that is not legal here", "a1a8"],
    ["a better move that is not a move", "better"],
    ["a better move for the wrong side", "e7e5"],
  ])("draws no arrow for %s", (_, best) => {
    const view = boardView(game, [aMistake(9, { best_move: best })], 8);

    expect(view.better).toBeNull();
    expect(view.played).toEqual({ from: "c3", to: "d5" });
  });
});

describe("the move players near the goal most often play", () => {
  const start = sequence("e2e4 e7e5");
  const human = (...moves: (readonly [string, string])[]) =>
    moves.map(([san, uci], index) => ({ san, uci, pct: 40 - index * 10 }));
  const arrowFor = (
    moves: ReturnType<typeof human> | null,
    overrides: Partial<FlaggedMove> = {},
  ) =>
    boardView(
      start,
      [aMistake(1, { best_move: "d2d4", human_moves: moves, ...overrides })],
      0,
    ).human;

  test("is drawn from the first move it names, with its name for the label", () => {
    expect(arrowFor(human(["Nf3", "g1f3"], ["Nc3", "b1c3"]))).toEqual({
      from: "g1",
      to: "f3",
      san: "Nf3",
    });
  });

  test("is drawn when there is no better move to draw", () => {
    expect(arrowFor(human(["Nf3", "g1f3"]), { best_move: null })).toEqual({
      from: "g1",
      to: "f3",
      san: "Nf3",
    });
  });

  test("castles by the king's two squares", () => {
    const castled = sequence("e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 d2d3");
    const view = boardView(
      castled,
      [
        aMistake(7, {
          move: "d2d3",
          best_move: null,
          human_moves: human(["O-O", "e1g1"]),
        }),
      ],
      6,
    );

    expect(view.human).toEqual({ from: "e1", to: "g1", san: "O-O" });
  });

  test.each([
    ["the better move", [["d4", "d2d4"]]],
    ["the move played", [["e4", "e2e4"]]],
  ] as const)("is not drawn when it is %s", (_, moves) => {
    expect(arrowFor(human(...moves))).toBeNull();
  });

  test.each([
    ["not there", null],
    ["empty", []],
    ["not a legal move here", human(["Qh5", "d1h5"])],
    ["not a move", human(["Nf3", "knight"])],
    ["for the wrong side", human(["e5", "e7e5"])],
  ])("is not drawn when the moves are %s", (_, moves) => {
    expect(arrowFor(moves)).toBeNull();
  });

  describe("under the last leg of a knight's arrow", () => {
    const pawnThenKnight = sequence("d2d3 e7e5 g1f3 b8c6 c1e3");
    const viewOf = (best: string, goal: readonly [string, string]) =>
      boardView(
        pawnThenKnight,
        [aMistake(5, { best_move: best, human_moves: human(goal) })],
        4,
      );
    const lonelyKnight = (best: string, goal: string, played: string) => {
      const fens = ["4k3/8/8/8/8/1K6/8/1N6 w - - 0 1"];
      const replayed = {
        fens,
        sans: ["Kb4"],
        squares: [{ from: played.slice(0, 2), to: played.slice(2) }],
        unplayed: 0,
      };
      return boardView(
        replayed,
        [aMistake(1, { best_move: best, human_moves: human(["K", goal]) })],
        0,
      );
    };

    test("is not drawn when it is the one-square move from the knight's corner into its target", () => {
      const view = viewOf("f3d4", ["d4", "d3d4"]);

      expect(view.better).toEqual({ from: "f3", to: "d4" });
      expect(view.human).toBeNull();
    });

    test("is not drawn either when the knight's long leg runs along the file", () => {
      const view = lonelyKnight("b1c3", "b3c3", "b3b4");

      expect(view.better).toEqual({ from: "b1", to: "c3" });
      expect(view.human).toBeNull();
    });

    test("is still drawn for a pawn push elsewhere", () => {
      const view = viewOf("f3d4", ["e4", "e2e4"]);

      expect(view.human).toEqual({ from: "e2", to: "e4", san: "e4" });
    });

    test("is still drawn for a king's move that does not start at the corner", () => {
      const view = lonelyKnight("b1c3", "b3b2", "b3b4");

      expect(view.human).toEqual({ from: "b3", to: "b2", san: "K" });
    });

    test("is still drawn when the knight is the move it names and the better move is the pawn push", () => {
      const view = viewOf("d3d4", ["Nxd4", "f3d4"]);

      expect(view.human).toEqual({ from: "f3", to: "d4", san: "Nxd4" });
    });

    test("is still drawn when the better move is not a knight's", () => {
      const view = boardView(
        sequence("e2e4 e7e5"),
        [
          aMistake(1, {
            best_move: "d2d4",
            human_moves: human(["d3", "d2d3"]),
          }),
        ],
        0,
      );

      expect(view.human).toEqual({ from: "d2", to: "d3", san: "d3" });
    });
  });

  test("is not drawn on a position that is not before a mistake", () => {
    const mistake = aMistake(1, {
      best_move: "d2d4",
      human_moves: human(["Nf3", "g1f3"]),
    });

    expect(boardView(start, [mistake], 1).human).toBeNull();
  });
});

describe("the rows of the board key", () => {
  const withLine = aMistake(3, {
    human_moves: [{ san: "Nf3", uci: "g1f3", pct: 40 }],
  });

  test("are none when there are no mistakes to draw", () => {
    expect(keyRowsFor([])).toEqual([]);
  });

  test("are the better move and the played move when no mistake has a line", () => {
    expect(keyRowsFor([aMistake(3), aMistake(5, { human_moves: [] })])).toEqual(
      ["better", "played"],
    );
  });

  test("add the goal arrow when any mistake has a line", () => {
    expect(keyRowsFor([aMistake(3), withLine])).toEqual([
      "better",
      "goal",
      "played",
    ]);
  });
});

describe("the severities in a game", () => {
  test("are none when there are no mistakes", () => {
    expect(severitiesIn([])).toEqual([]);
  });

  test("are listed once each, mildest first, whatever order the mistakes come in", () => {
    expect(
      severitiesIn([
        aMistake(3, { severity: "blunder" }),
        aMistake(5, { severity: "inaccuracy" }),
        aMistake(7, { severity: "blunder" }),
      ]),
    ).toEqual(["inaccuracy", "blunder"]);
  });
});
