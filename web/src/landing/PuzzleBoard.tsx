import { Board } from "@/review/Board";
import type { BoardView } from "@/review/position";
import { PUZZLE_CAPTION, PUZZLE_FEN } from "./puzzleData";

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
