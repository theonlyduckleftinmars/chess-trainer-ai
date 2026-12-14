import { Link } from "@tanstack/react-router";
import { ExternalLink, Target } from "lucide-react";
import { FormButton } from "@/components/FormButton";
import { Mono } from "@/components/Mono";
import { PageHeading } from "@/components/PageHeading";
import { describeGame } from "@/games/describe";
import type { GameDetail } from "@/lib/endpoints";
import { textLink } from "@/lib/utils";
import { siteNames, timeClassLabel } from "@/lib/vocab";
import { BackLink } from "./BackLink";
import { originalGameUrl } from "./gameLink";
import { OpeningLine } from "./OpeningLine";
import { ICON_STROKE } from "./styles";

const NOTE =
  "inline-flex items-center gap-2 rounded-sm border border-line bg-paper px-3 py-2";

function GoalNote({ game }: { game: GameDetail }) {
  const where = `${siteNames[game.site]} ${timeClassLabel(game.site, game.time_class)}`;
  if (game.goal) {
    return (
      <p className={NOTE}>
        <Target
          aria-hidden="true"
          className="size-4 shrink-0 text-cobalt"
          strokeWidth={ICON_STROKE}
        />
        <span>
          Judged against your goal of{" "}
          <Mono className="font-medium text-cobalt">
            {game.goal.goal_rating}
          </Mono>{" "}
          <small className="text-small text-muted">in {where}</small>
        </span>
      </p>
    );
  }
  return (
    <p className={NOTE}>
      <span>
        No goal set for {where}.{" "}
        <Link to="/settings" className={textLink}>
          Set a goal
        </Link>
      </span>
    </p>
  );
}

export function ReviewHeader({
  game,
  reviewed,
}: {
  game: GameDetail;
  reviewed: boolean;
}) {
  const url = originalGameUrl(game.site, game.external_id);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <BackLink />
        {url && (
          <FormButton asChild variant="outline">
            <a href={url} target="_blank" rel="noopener noreferrer">
              View on {siteNames[game.site]}
              <ExternalLink
                aria-hidden="true"
                className="size-5"
                strokeWidth={ICON_STROKE}
              />
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          </FormButton>
        )}
      </div>
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <div className="grid min-w-0 gap-2">
          <div className="[&>h1]:mb-0">
            <PageHeading>{describeGame(game)}</PageHeading>
          </div>
          {game.opening && (
            <div className="grid gap-1 text-muted">
              <OpeningLine game={game} />
            </div>
          )}
        </div>
        {reviewed && <GoalNote game={game} />}
      </div>
    </>
  );
}
