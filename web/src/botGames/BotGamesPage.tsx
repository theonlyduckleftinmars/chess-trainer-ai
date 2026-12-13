import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Card } from "@/components/Card";
import { FailureNotice } from "@/components/FailureNotice";
import { PageHeading } from "@/components/PageHeading";
import { notice, rowLink, sectionTitle } from "@/components/printStyles";
import { botGamesQuery, isPlaying, type BotGame } from "@/lib/botGames";
import { goalsQuery, type Goal } from "@/lib/endpoints";
import { useEnded } from "@/lib/useEnded";
import { cn } from "@/lib/utils";
import { GameRow } from "./GameRow";
import { StartForm } from "./StartForm";

const noticeWithLink = cn(
  notice,
  "flex w-fit max-w-full flex-wrap items-center gap-x-4 gap-y-2",
);

function Start({
  goals,
  playing,
}: {
  goals: readonly Goal[];
  playing: boolean;
}) {
  if (goals.length > 0) return <StartForm goals={goals} playing={playing} />;
  return (
    <p className={noticeWithLink}>
      Set a rating goal first. The goal bot plays at your goal rating.{" "}
      <Link to="/settings" className={rowLink}>
        Set a goal
      </Link>
    </p>
  );
}

function Recent({ games }: { games: readonly BotGame[] }) {
  return (
    <Card as="section" aria-labelledby="recent-heading" className="p-0">
      <h2
        id="recent-heading"
        className={cn(sectionTitle, "px-4 pt-4 pb-3 md:px-6 md:pt-6")}
      >
        Recent games
      </h2>
      {games.length === 0 ? (
        <p className="px-4 pb-4 md:px-6 md:pb-6">No bot games yet.</p>
      ) : (
        <ul className="border-t border-line">
          {games.map((game) => (
            <GameRow key={game.id} game={game} />
          ))}
        </ul>
      )}
    </Card>
  );
}

export function BotGamesPage() {
  const games = useQuery(botGamesQuery);
  const goals = useQuery(goalsQuery);
  const playing = !!games.data?.some(isPlaying);
  const finished = useEnded(playing);

  return (
    <div>
      <PageHeading>Bot games</PageHeading>
      <p className="mb-6 max-w-[65ch] text-muted-foreground">
        Watch your bot play a bot at your goal rating. You don&apos;t move any
        pieces: the game is played for you in a few seconds and you step through
        it here. Until a bot fitted to your games is ready, your bot is Maia-2
        playing like a typical player at your current rating.
      </p>
      <div className="grid gap-8">
        {games.isError && (
          <FailureNotice
            error={games.error}
            onRetry={() => void games.refetch()}
          />
        )}
        {goals.isError && (
          <FailureNotice
            error={goals.error}
            onRetry={() => void goals.refetch()}
          />
        )}
        {games.isPending || goals.isPending ? (
          !games.isError &&
          !goals.isError && (
            <p role="status" className="text-muted-foreground">
              Loading your bot games...
            </p>
          )
        ) : (
          <>
            {goals.data && <Start goals={goals.data} playing={playing} />}
            {games.data && <Recent games={games.data} />}
          </>
        )}
      </div>
      <p role="status" className="sr-only">
        {playing
          ? "Playing your bot game."
          : finished > 0
            ? "Your bot game finished."
            : ""}
      </p>
    </div>
  );
}
