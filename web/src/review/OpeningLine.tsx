import type { GameDetail } from "@/lib/endpoints";
import { namedLinesMeaning } from "@/lib/vocab";
import { moveNumber } from "./labels";

function exitText(exit: GameDetail["book_exit"]) {
  if (!exit) return "The game ended inside the named lines.";
  const move = moveNumber(exit.ply);
  if (exit.by === "user") return `You left the named lines on move ${move}.`;
  if (exit.by === "opponent") {
    return `Your opponent left the named lines on move ${move}.`;
  }
  return `The named line ended on move ${Math.max(1, moveNumber(exit.ply - 1))}.`;
}

export function OpeningLine({ game }: { game: GameDetail }) {
  if (!game.opening) return null;
  return (
    <div className="grid gap-1">
      <p>
        Opening: {game.opening.name}. {exitText(game.book_exit)}
      </p>
      <p className="text-sm text-muted-foreground">{namedLinesMeaning}</p>
    </div>
  );
}
