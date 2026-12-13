import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Chessboard } from "react-chessboard";
import { Card } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { gameQuery, type Game, type GameDetail } from "@/lib/endpoints";
import {
  boardView,
  openingPosition,
  playableMistakes,
  replay,
} from "@/review/position";
import { Counts } from "./Counts";
import { countParts, dayOf, gameParts } from "./describe";

const LAST_MOVE = { backgroundColor: "var(--last-move)" };
const BOARD = {
  lightSquareStyle: { backgroundColor: "var(--sq-light)" },
  darkSquareStyle: { backgroundColor: "var(--sq-dark)" },
  showNotation: false,
  allowDragging: false,
  showAnimations: false,
};
const NOUNS = { win: "win", loss: "loss", draw: "draw" } as const;

type Reviewed = Game & { counts: NonNullable<Game["counts"]> };

export function nextGame(games: readonly Game[]): Reviewed | undefined {
  return games.find(
    (game): game is Reviewed =>
      game.analysis_status === "done" &&
      game.counts !== null &&
      countParts(game.counts).length > 0,
  );
}

function boardOf(detail: GameDetail) {
  const replayed = replay(detail.moves);
  const mistakes = playableMistakes(detail.flagged, replayed);
  return boardView(replayed, mistakes, openingPosition(mistakes, replayed));
}

function Thumbnail({ game }: { game: Game }) {
  const detail = useQuery(gameQuery(game.id)).data;
  const view = detail && boardOf(detail);
  const tinted = view?.played
    ? { [view.played.from]: LAST_MOVE, [view.played.to]: LAST_MOVE }
    : {};

  return (
    <div
      aria-hidden="true"
      inert
      className="board-plate size-18 overflow-hidden rounded-board border-2 border-board-frame bg-sq-light @min-[35rem]/next:size-22"
    >
      {view && (
        <Chessboard
          options={{
            ...BOARD,
            position: view.fen,
            boardOrientation: game.user_color,
            squareStyles: tinted,
          }}
        />
      )}
    </div>
  );
}

function title(game: Reviewed) {
  const { inaccuracy, mistake, blunder } = game.counts;
  const moves = inaccuracy + mistake + blunder;
  const flagged = moves === 1 ? "flagged move" : `${moves} flagged moves`;
  return `Next: the ${flagged} in your ${NOUNS[game.result]} on ${dayOf(game.played_at)}`;
}

export function NextCard({ game }: { game: Reviewed }) {
  const { result, side, timeClass, ratings } = gameParts(game);

  return (
    <Card
      as="section"
      aria-labelledby="next-heading"
      className="@container/next"
    >
      <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-center gap-6 @min-[35rem]/next:grid-cols-[5.5rem_minmax(0,1fr)_auto]">
        <Thumbnail game={game} />
        <div>
          <h2
            id="next-heading"
            className="text-card-title leading-[1.35] lg:text-[1.25rem]"
          >
            {title(game)}
          </h2>
          <p className="mt-1 text-small text-muted">
            {`${result} ${side} · ${timeClass} · `}
            <Mono>{ratings}</Mono>
            {game.opening && ` · ${game.opening.name}`}
          </p>
          <Counts counts={game.counts} className="mt-2 gap-x-4 text-small" />
        </div>
        <Button asChild className="col-span-full @min-[35rem]/next:col-span-1">
          <Link to="/games/$gameId" params={{ gameId: game.id }}>
            Open the review
            <ArrowGlyph />
          </Link>
        </Button>
      </div>
    </Card>
  );
}
