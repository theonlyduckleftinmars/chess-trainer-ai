import { Board } from "@/review/Board";
import type { BoardView } from "@/review/position";

const PUZZLE_FEN =
  "r1bq1rk1/pp3ppp/2pb1n2/8/3PP3/2N5/PP3PPP/R1BQKB1R w KQ - 1 8";
const PUZZLE_CAPTION = "White to play after Bd6.";

const view: BoardView = {
  fen: PUZZLE_FEN,
  played: { from: "e7", to: "d6" },
  better: null,
  human: null,
};

export default function PuzzleBoard() {
  return (
    <Board
      view={view}
      label={`The puzzle position. ${PUZZLE_CAPTION}`}
      caption={PUZZLE_CAPTION}
      orientation="white"
      keyRows={[]}
      animated={false}
    />
  );
}
