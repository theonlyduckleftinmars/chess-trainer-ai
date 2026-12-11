import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useCallback, useMemo, useState } from "react";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { PageHeading } from "@/components/PageHeading";
import { notice, sectionTitle } from "@/components/printStyles";
import type { ApiError } from "@/lib/api";
import { botGameFailureMessage } from "@/lib/apiMessages";
import {
  botGameQuery,
  botGamesQuery,
  deleteBotGame,
  isPlaying,
  type BotGameDetail,
} from "@/lib/botGames";
import { useEnded } from "@/lib/useEnded";
import { useUserMutation } from "@/lib/userMutation";
import { cn } from "@/lib/utils";
import { BackLink } from "@/review/BackLink";
import { Board } from "@/review/Board";
import { Controls } from "@/review/Controls";
import { unplayedMessage } from "@/review/labels";
import { MoveList } from "@/review/MoveList";
import { clampPosition, lastPosition, replay } from "@/review/position";
import { panel } from "@/review/styles";
import { useArrowKeys } from "@/review/useArrowKeys";
import { Bots } from "./Bots";
import { describeBotGame, positionText, resultText } from "./describe";

function useDeleteBotGame(botGameId: string) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  return useUserMutation({
    mutationFn: (_: void, owner) => deleteBotGame(botGameId, owner),
    onSuccess: async () => {
      queryClient.setQueryData(
        botGamesQuery.queryKey,
        (games) => games && games.filter((game) => game.id !== botGameId),
      );
      await navigate({ to: "/bot-games" });
      queryClient.removeQueries({ queryKey: botGameQuery(botGameId).queryKey });
    },
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: botGamesQuery.queryKey }),
  });
}

function Waiting({ game }: { game: BotGameDetail }) {
  if (game.status === "failed" || game.status === "done") {
    return (
      <p role="alert" className={cn(panel, "font-semibold text-destructive")}>
        {game.status === "failed"
          ? `The game failed. ${botGameFailureMessage(game.error_code)}`
          : "We couldn't read this game's moves."}
      </p>
    );
  }
  return (
    <p className={panel}>
      {game.status === "queued"
        ? "Waiting for a turn to play. This page updates when the game is ready."
        : "Playing the game. This takes a few seconds."}
    </p>
  );
}

export function BotGameReplay({
  game,
  failure,
  onRetry,
}: {
  game: BotGameDetail;
  failure: ApiError | null;
  onRetry: () => void;
}) {
  const replayed = useMemo(() => replay(game.moves ?? []), [game.moves]);
  const [chosen, setChosen] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const remove = useDeleteBotGame(game.id);
  const playing = isPlaying(game);
  const finished = useEnded(playing);

  const last = lastPosition(replayed);
  const position = clampPosition(chosen, replayed);
  const select = useCallback(
    (next: number) => setChosen(clampPosition(next, replayed)),
    [replayed],
  );
  useArrowKeys(
    useCallback(() => select(position - 1), [select, position]),
    useCallback(() => select(position + 1), [select, position]),
  );

  const watchable = game.status === "done" && game.moves !== null;
  const label = positionText(replayed.sans, position, game);
  const orientation =
    (game.your_color === "white") !== flipped ? "white" : "black";
  const problem = watchable ? unplayedMessage(replayed) : null;

  function closeDialog() {
    remove.reset();
    setDeleting(false);
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <BackLink to="/bot-games">Bot games</BackLink>
        <FormButton variant="outline" onClick={() => setDeleting(true)}>
          Delete game
        </FormButton>
      </div>
      <div className="[&>h1]:mb-0">
        <PageHeading>{describeBotGame(game)}</PageHeading>
      </div>
      <Bots game={game} />
      {problem && (
        <p
          role="alert"
          className={cn(notice, "font-semibold text-destructive")}
        >
          {problem}
        </p>
      )}
      {failure && <FailureNotice error={failure} onRetry={onRetry} />}
      {watchable ? (
        <div className="grid items-start gap-4 md:grid-cols-2 md:grid-rows-[auto_1fr] md:gap-x-6">
          <div className="grid min-w-0 gap-4 md:col-start-1 md:row-span-2 md:row-start-1">
            <Board
              view={{
                fen: replayed.fens[position],
                played: null,
                better: null,
                human: null,
              }}
              label={`Chess board. ${label}`}
              caption={label}
              orientation={orientation}
              keyRows={[]}
            />
            <Controls
              position={position}
              last={last}
              onSelect={select}
              onFlip={() => setFlipped(!flipped)}
            />
          </div>
          <div className={cn(panel, "md:col-start-2 md:row-start-1")}>
            <h2 className={sectionTitle}>Result</h2>
            <p className="mt-2 text-lg">{resultText(game)}</p>
          </div>
          <div className="min-w-0 md:col-start-2 md:row-start-2">
            <MoveList
              replayed={replayed}
              mistakes={[]}
              position={position}
              onSelect={select}
            />
          </div>
        </div>
      ) : (
        <Waiting game={game} />
      )}
      <p role="status" className="sr-only">
        {watchable ? label : ""}
      </p>
      <p role="status" className="sr-only">
        {playing
          ? "Playing this game."
          : finished > 0 && watchable
            ? "The game is ready."
            : ""}
      </p>
      <ConfirmDialog
        open={deleting}
        title="Delete this bot game?"
        confirmLabel="Delete"
        pendingLabel="Deleting..."
        pending={remove.isPending}
        onConfirm={() => remove.mutate()}
        onClose={closeDialog}
      >
        <p>
          This removes the game from your list. It doesn&apos;t give back one of
          today&apos;s 5 bot games.
        </p>
        {remove.error && <FailureNotice error={remove.error} />}
      </ConfirmDialog>
    </div>
  );
}
