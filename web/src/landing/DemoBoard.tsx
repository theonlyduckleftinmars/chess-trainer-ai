import { Board } from "@/review/Board";
import { humanArrowText } from "@/review/labels";
import type { BoardView } from "@/review/position";
import { DEMO_CAPTION, DEMO_FEN, DEMO_MOVES, type DemoGoal } from "./demoMoves";

export default function DemoBoard({ goal }: { goal: DemoGoal }) {
  const [top] = DEMO_MOVES[goal];
  const view: BoardView = {
    fen: DEMO_FEN,
    played: null,
    better: null,
    human: { from: top.uci.slice(0, 2), to: top.uci.slice(2, 4), san: top.san },
  };

  return (
    <Board
      view={view}
      label={`Chess board. ${DEMO_CAPTION} ${humanArrowText(top.san)}`}
      caption={DEMO_CAPTION}
      orientation="white"
      showKey={false}
    />
  );
}
