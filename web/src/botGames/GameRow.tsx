import { Link } from "@tanstack/react-router";
import { RefreshCw } from "lucide-react";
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
      <p className="col-start-2 row-start-2 text-sm font-semibold text-destructive">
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
    <p className="col-start-2 row-start-2 flex items-center gap-2 text-sm text-muted-foreground">
      {game.status === "running" && (
        <RefreshCw aria-hidden="true" className="size-4 shrink-0" />
      )}
      {text}
    </p>
  );
}

export function GameRow({ game }: { game: BotGame }) {
  return (
    <li className="relative grid grid-cols-[3.75rem_minmax(0,1fr)] gap-y-1 border-b bg-paper px-3 pt-1 pb-3 transition-colors hover:bg-accent md:grid-cols-[4.5rem_minmax(0,1fr)] md:px-2">
      <span
        aria-hidden="true"
        className={cn(
          "col-start-1 row-span-2 row-start-1 flex min-h-11 items-center self-start text-lg/[1.1] font-extrabold tracking-[0.005em] font-stretch-[68%] md:text-[1.375rem]/[1.1]",
          game.status !== "done" || game.result !== game.your_color
            ? "text-muted-foreground"
            : undefined,
        )}
      >
        {badge(game)}
      </span>
      <Link
        to="/bot-games/$botGameId"
        params={{ botGameId: game.id }}
        className="col-start-2 row-start-1 flex min-h-11 items-center font-semibold outline-none after:absolute after:inset-0 focus-visible:after:-outline-offset-4 focus-visible:after:outline-2 focus-visible:after:outline-ring max-md:text-sm"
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
          <span>
            {game.your_rating} vs {game.goal_rating}
          </span>
          <span className="font-medium text-muted-foreground">
            {dayOf(game.created_at)}
          </span>
        </span>
      </Link>
      <StatusLine game={game} />
    </li>
  );
}
