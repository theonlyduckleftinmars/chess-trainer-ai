import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { z } from "zod";
import { FailureNotice } from "@/components/FailureNotice";
import { PageHeading } from "@/components/PageHeading";
import { rowLink } from "@/components/printStyles";
import { gameQuery } from "@/lib/endpoints";
import { BackLink } from "./BackLink";
import { GameReview } from "./GameReview";

function GameNotFound() {
  return (
    <>
      <PageHeading>Game not found</PageHeading>
      <Link to="/games" className={rowLink}>
        Go to your games
      </Link>
    </>
  );
}

function LoadedGame({ gameId }: { gameId: string }) {
  const game = useQuery(gameQuery(gameId));

  if (game.data) {
    return (
      <GameReview
        key={game.data.id}
        game={game.data}
        failure={game.error}
        onRetry={() => void game.refetch()}
      />
    );
  }
  if (game.isError && game.error.code === "not_found") return <GameNotFound />;
  return (
    <>
      <div className="mb-4">
        <BackLink />
      </div>
      <PageHeading>Game review</PageHeading>
      {game.isError ? (
        <FailureNotice error={game.error} onRetry={() => void game.refetch()} />
      ) : (
        <p role="status">Loading...</p>
      )}
    </>
  );
}

export function ReviewPage() {
  const { gameId } = useParams({ strict: false });
  const id = z.uuid().safeParse(gameId);

  return id.success ? <LoadedGame gameId={id.data} /> : <GameNotFound />;
}
