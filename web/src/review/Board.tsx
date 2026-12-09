import { Chessboard } from "react-chessboard";
import type { BoardView } from "./position";
import { useReducedMotion } from "./useReducedMotion";

const PLAYED_SQUARE = { boxShadow: "inset 0 0 0 4px rgb(234 88 12)" };
const BETTER_ARROW = "rgb(22 163 74)";

export function Board({
  view,
  label,
  orientation,
}: {
  view: BoardView;
  label: string;
  orientation: "white" | "black";
}) {
  const reducedMotion = useReducedMotion();
  const { played, better } = view;

  return (
    <div role="img" aria-label={label}>
      <div inert>
        <Chessboard
          options={{
            position: view.fen,
            boardOrientation: orientation,
            allowDragging: false,
            showAnimations: !reducedMotion,
            squareStyles: played
              ? { [played.from]: PLAYED_SQUARE, [played.to]: PLAYED_SQUARE }
              : {},
            arrows: better
              ? [
                  {
                    startSquare: better.from,
                    endSquare: better.to,
                    color: BETTER_ARROW,
                  },
                ]
              : [],
          }}
        />
      </div>
    </div>
  );
}
