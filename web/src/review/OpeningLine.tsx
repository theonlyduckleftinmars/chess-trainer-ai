import type { GameDetail } from "@/lib/endpoints";
import { moveNumber } from "./labels";

export function exitText(exit: GameDetail["book_exit"]) {
  if (!exit) return "The game ended inside the named lines.";
  const move = moveNumber(exit.ply);
  if (exit.by === "user") return `You left the named lines on move ${move}.`;
  if (exit.by === "opponent") {
    return `Your opponent left the named lines on move ${move}.`;
  }
  return `The named line ended on move ${move}.`;
}

export function OpeningLine({ game }: { game: GameDetail }) {
  if (!game.opening) return null;
  return (
    <div className="grid gap-1">
      <p>
        Opening: {game.opening.name}. {exitText(game.book_exit)}
      </p>
      <p className="text-sm text-muted-foreground">
        Named lines are the opening moves that have a name in Lichess's list of
        openings.
      </p>
    </div>
  );
}
