import { Link } from "@tanstack/react-router";
import {
  Hourglass,
  Minus,
  RefreshCw,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useRef } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { SideMark } from "@/components/SideMark";
import { apiMessage, reviewFailureMessage } from "@/lib/apiMessages";
import { isReviewing, type Game } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { reviewWords } from "@/lib/vocab";
import { Counts } from "./Counts";
import { countParts, countsText, describeGame, gameParts } from "./describe";
import { REVIEW_LIMIT_REACHED, useReview } from "./useReview";

const reviewCell =
  "col-span-2 col-start-1 row-start-3 mt-2 text-sm md:col-span-1 md:col-start-3 md:row-span-2 md:row-start-1 md:mt-0 md:max-w-52 md:self-center md:pl-4 md:text-right";
const noteCell =
  "col-span-full row-start-4 mt-1 text-sm md:col-span-3 md:col-start-2 md:row-start-3 md:mt-2";

const slot = "flex min-h-11 items-center gap-2 md:min-h-0 md:justify-end";

function Slot({
  icon: Icon,
  words,
  className,
}: {
  icon: LucideIcon;
  words: string;
  className?: string;
}) {
  return (
    <p className={cn(reviewCell, slot, className)}>
      <Icon aria-hidden="true" className="size-4 shrink-0" />
      {words}
    </p>
  );
}

function ReviewLine({ game }: { game: Game }) {
  const { analysis_status: status, counts } = game;
  if (status === "queued") {
    return (
      <Slot
        icon={Hourglass}
        words={reviewWords.queued}
        className="text-muted-foreground"
      />
    );
  }
  if (status === "running") {
    return (
      <Slot
        icon={RefreshCw}
        words={reviewWords.running}
        className="text-muted-foreground"
      />
    );
  }
  if (status === "failed") {
    return (
      <Slot
        icon={TriangleAlert}
        words="Review failed."
        className="font-semibold text-destructive"
      />
    );
  }
  if (counts && countParts(counts).length > 0) {
    return (
      <Counts counts={counts} className={cn(reviewCell, "md:justify-end")} />
    );
  }
  if (counts) {
    return (
      <p className={cn(reviewCell, "text-muted-foreground")}>
        {countsText(counts)}
      </p>
    );
  }
  return (
    <Slot icon={Minus} words="Not reviewed" className="text-muted-foreground" />
  );
}

export function GameRow({
  game,
  paused,
  autoFocus,
  onLimitReached,
}: {
  game: Game;
  paused: boolean;
  autoFocus: boolean;
  onLimitReached: () => void;
}) {
  const link = useRef<HTMLAnchorElement>(null);
  const review = useReview(game.id, onLimitReached);
  const summary = describeGame(game);
  const { result, side, timeClass, ratings, day } = gameParts(game);

  useEffect(() => {
    if (autoFocus) link.current?.focus();
  }, [autoFocus]);

  const failed = game.analysis_status === "failed";
  const canReview = failed || (!isReviewing(game) && !game.counts);
  const label = failed ? "Try again" : "Review";
  const limitNote = paused && review.error?.code === REVIEW_LIMIT_REACHED;
  const errorNote = review.error && review.error.code !== REVIEW_LIMIT_REACHED;

  return (
    <li className="relative grid grid-cols-[3.75rem_minmax(0,1fr)_auto] gap-y-1 border-b bg-paper px-3 pt-1 pb-3 transition-colors hover:bg-accent md:grid-cols-[4.5rem_minmax(0,1fr)_auto_auto] md:px-2">
      <span
        aria-hidden="true"
        className={cn(
          "col-start-1 row-span-2 row-start-1 flex min-h-11 items-center self-start text-lg/[1.1] font-extrabold tracking-[0.005em] font-stretch-[68%] md:text-[1.375rem]/[1.1]",
          game.result !== "win" && "text-muted-foreground",
        )}
      >
        {result}
      </span>
      <Link
        ref={link}
        to="/games/$gameId"
        params={{ gameId: game.id }}
        className="col-span-2 col-start-2 row-start-1 flex min-h-11 items-center font-semibold outline-none after:absolute after:inset-0 focus-visible:after:-outline-offset-4 focus-visible:after:outline-2 focus-visible:after:outline-ring max-md:text-sm md:col-span-1"
      >
        <span className="sr-only">{summary}</span>
        <span
          aria-hidden="true"
          className="flex flex-wrap items-center gap-x-4 max-md:gap-x-3"
        >
          <span className="inline-flex items-center gap-1.5">
            <SideMark black={game.user_color === "black"} />
            {side}
          </span>
          <span>{timeClass}</span>
          <span>{ratings}</span>
          <span className="font-medium text-muted-foreground">{day}</span>
        </span>
      </Link>
      {game.opening && (
        <p className="col-span-2 col-start-2 row-start-2 text-sm text-muted-foreground max-md:truncate md:col-span-1">
          {game.opening.name}
        </p>
      )}
      <ReviewLine game={game} />
      {canReview && (
        <FormButton
          variant={failed ? "outline" : "default"}
          className="relative col-start-3 row-start-3 mt-2 ml-3 self-center md:col-start-4 md:row-span-2 md:row-start-1 md:mt-0"
          aria-label={`${label}: ${summary}`}
          disabled={paused}
          busy={review.isPending}
          onClick={() => {
            link.current?.focus();
            review.mutate();
          }}
        >
          {label}
        </FormButton>
      )}
      {(failed || limitNote || errorNote) && (
        <div className={cn(noteCell, "grid gap-2")}>
          {failed && (
            <p className="text-muted-foreground">
              {reviewFailureMessage(game.analysis_error)}
            </p>
          )}
          {limitNote && (
            <p className="text-muted-foreground">
              {apiMessage(REVIEW_LIMIT_REACHED)}
            </p>
          )}
          {errorNote && <FailureNotice error={review.error} />}
        </div>
      )}
    </li>
  );
}
