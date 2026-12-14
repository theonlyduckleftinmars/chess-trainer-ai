import { Link } from "@tanstack/react-router";
import { RefreshCw } from "lucide-react";
import { Mono } from "@/components/Mono";
import { errorText } from "@/components/printStyles";
import { SideMark } from "@/components/SideMark";
import { botGameFailureMessage } from "@/lib/apiMessages";
import type { BotGame } from "@/lib/botGames";
import { dayOf } from "@/games/describe";
import { cn } from "@/lib/utils";
import { colorNames, timeClassLabel } from "@/lib/vocab";
import { describeBotGame, resultText } from "./describe";

const badges = {
  queued: "Queued",
  running: "Playing",
  failed: "Failed",
} as const;

function badge(game: BotGame) {
  if (game.status !== "done") return badges[game.status];
  if (game.result === null) return "Done";
  if (game.result === "draw") return "Draw";
  return game.result === game.your_color ? "Won" : "Lost";
}

function StatusLine({ game }: { game: BotGame }) {
  if (game.status === "failed") {
    return (
      <p className={cn(errorText, "col-start-2 row-start-2")}>
        Failed. {botGameFailureMessage(game.error_code)}
      </p>
    );
  }
  const text =
    game.status === "queued"
      ? "Waiting for a turn to play"
      : game.status === "running"
        ? "Playing. This takes a few seconds"
        : resultText(game);
  return (
    <p className="col-start-2 row-start-2 flex items-center gap-2 text-small text-muted">
      {game.status === "running" && (
        <RefreshCw aria-hidden="true" className="size-4 shrink-0" />
      )}
      {text}
    </p>
  );
}

export function GameRow({ game }: { game: BotGame }) {
  return (
    <li className="relative grid grid-cols-[3.75rem_minmax(0,1fr)] gap-y-1 border-b border-line bg-paper px-4 pt-1 pb-3 transition-colors last:rounded-b-lg last:border-b-0 hover:bg-accent md:grid-cols-[4.5rem_minmax(0,1fr)] md:px-6">
      <span
        aria-hidden="true"
        className={cn(
          "col-start-1 row-span-2 row-start-1 flex min-h-11 items-center self-start font-medium",
          game.status !== "done" || game.result !== game.your_color
            ? "text-muted"
            : "text-ink",
        )}
      >
        {badge(game)}
      </span>
      <Link
        to="/bot-games/$botGameId"
        params={{ botGameId: game.id }}
        className="col-start-2 row-start-1 flex min-h-11 items-center font-medium outline-none after:absolute after:inset-0 focus-visible:after:-outline-offset-4 focus-visible:after:outline-2 focus-visible:after:outline-cobalt max-md:text-sm"
      >
        <span className="sr-only">{describeBotGame(game)}</span>
        <span
          aria-hidden="true"
          className="flex flex-wrap items-center gap-x-4 max-md:gap-x-3"
        >
          <span className="inline-flex items-center gap-1.5">
            <SideMark black={game.your_color === "black"} />
            as {colorNames[game.your_color]}
          </span>
          <span>{timeClassLabel(game.site, game.time_class)}</span>
          <Mono>
            {game.your_rating} vs {game.goal_rating}
          </Mono>
          <span className="font-normal text-muted">
            {dayOf(game.created_at)}
          </span>
        </span>
      </Link>
      <StatusLine game={game} />
    </li>
  );
}
