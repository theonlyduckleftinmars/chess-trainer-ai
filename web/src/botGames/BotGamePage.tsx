import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { z } from "zod";
import { FailureNotice } from "@/components/FailureNotice";
import { PageHeading } from "@/components/PageHeading";
import { rowLink } from "@/components/printStyles";
import { botGameQuery } from "@/lib/botGames";
import { BackLink } from "@/review/BackLink";
import { BotGameReplay } from "./BotGameReplay";

function BotGameNotFound() {
  return (
    <>
      <PageHeading>Bot game not found</PageHeading>
      <Link to="/bot-games" className={rowLink}>
        Go to your bot games
      </Link>
    </>
  );
}

function LoadedBotGame({ botGameId }: { botGameId: string }) {
  const game = useQuery(botGameQuery(botGameId));

  if (game.data) {
    return (
      <BotGameReplay
        key={game.data.id}
        game={game.data}
        failure={game.error}
        onRetry={() => void game.refetch()}
      />
    );
  }
  if (game.isError && game.error.code === "not_found") {
    return <BotGameNotFound />;
  }
  return (
    <>
      <div className="mb-4">
        <BackLink to="/bot-games">Bot games</BackLink>
      </div>
      <PageHeading>Bot game</PageHeading>
      {game.isError ? (
        <FailureNotice error={game.error} onRetry={() => void game.refetch()} />
      ) : (
        <p role="status">Loading...</p>
      )}
    </>
  );
}

export function BotGamePage() {
  const { botGameId } = useParams({ strict: false });
  const id = z.uuid().safeParse(botGameId);

  return id.success ? (
    <LoadedBotGame botGameId={id.data} />
  ) : (
    <BotGameNotFound />
  );
}
