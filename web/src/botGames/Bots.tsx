import { Mono } from "@/components/Mono";
import { SideMark } from "@/components/SideMark";
import type { BotGame } from "@/lib/botGames";
import { colorNames, type Color } from "@/lib/vocab";
import { yourBotText } from "./describe";

export const OPENING_NOTE =
  "Each side's first 5 moves come from named openings in the Lichess list. The bots play from move 6.";

function Side({ color }: { color: Color }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <SideMark black={color === "black"} />
      {colorNames[color]}
    </span>
  );
}

export function Bots({ game }: { game: BotGame }) {
  const goalColor = game.your_color === "white" ? "black" : "white";
  return (
    <div className="rounded-sm border border-line bg-paper px-4 py-3">
      <div className="grid gap-1">
        <p>
          <span className="font-medium">Your bot</span> (
          <Side color={game.your_color} />
          ): {yourBotText(game)}.
        </p>
        <p>
          <span className="font-medium">Goal bot</span> (
          <Side color={goalColor} />
          ): a typical{" "}
          <Mono className="font-medium text-cobalt">
            {game.goal_rating}
          </Mono>{" "}
          player.
        </p>
        <div className="grid gap-1 text-small text-muted">
          {game.your_source === "rating" && (
            <p>
              Your bot is plain Maia-2 at your rating. It isn&apos;t fitted to
              your games yet.
            </p>
          )}
          {game.same_group && (
            <p>
              Both bots play like the same Maia-2 rating group, so they play
              alike.
            </p>
          )}
          <p>{OPENING_NOTE}</p>
        </div>
      </div>
    </div>
  );
}
