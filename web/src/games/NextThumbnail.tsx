import { useQuery } from "@tanstack/react-query";
import { Chessboard } from "react-chessboard";
import { gameQuery, type Game, type GameDetail } from "@/lib/endpoints";
import {
  boardView,
  openingPosition,
  playableMistakes,
  replay,
} from "@/review/position";

const LAST_MOVE = { backgroundColor: "var(--last-move)" };
const BOARD = {
  lightSquareStyle: { backgroundColor: "var(--sq-light)" },
  darkSquareStyle: { backgroundColor: "var(--sq-dark)" },
  showNotation: false,
  allowDragging: false,
  showAnimations: false,
};

function boardOf(detail: GameDetail) {
  const replayed = replay(detail.moves);
  const mistakes = playableMistakes(detail.flagged, replayed);
  return boardView(replayed, mistakes, openingPosition(mistakes, replayed));
}

export default function NextThumbnail({ game }: { game: Game }) {
  const detail = useQuery(gameQuery(game.id)).data;
  const view = detail && boardOf(detail);
  if (!view) return null;
  const tinted = view.played
    ? { [view.played.from]: LAST_MOVE, [view.played.to]: LAST_MOVE }
    : {};

  return (
    <Chessboard
      options={{
        ...BOARD,
        position: view.fen,
        boardOrientation: game.user_color,
        squareStyles: tinted,
      }}
    />
  );
}
