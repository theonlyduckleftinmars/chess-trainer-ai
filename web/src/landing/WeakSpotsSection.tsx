import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { GoalsPanel } from "./GoalsPanel";
import { grid12, lead, sandFrame, screen, wrap } from "./styles";
import { WeakSpotsPanel } from "./WeakSpotsPanel";

function Column({
  id,
  title,
  children,
  panel,
}: {
  id?: string;
  title: string;
  children: string;
  panel: ReactNode;
}) {
  return (
    <article
      id={id}
      className="grid grid-cols-[minmax(0,1fr)] content-start gap-4 lg:col-span-6"
    >
      <h3 className="text-title">{title}</h3>
      <p className={cn(lead, "max-w-[52ch]")}>{children}</p>
      <div className={cn(sandFrame, "mt-4")}>{panel}</div>
    </article>
  );
}

export function WeakSpotsSection() {
  return (
    <section
      id="weak-spots"
      aria-labelledby="weak-spots-heading"
      className={screen}
    >
      <div className={wrap}>
        <h2
          id="weak-spots-heading"
          className="mb-8 max-w-[760px] text-headline text-balance"
        >
          Weak spots and review goals
        </h2>
        <div className={grid12}>
          <Column
            title="Groups each game's mistakes by phase and type"
            panel={<WeakSpotsPanel />}
          >
            Opening, middlegame or endgame, and what went wrong: a piece left to
            be taken, a missed checkmate.
          </Column>
          <Column
            id="goals"
            title="Sets one review goal per site and time control"
            panel={<GoalsPanel />}
          >
            Aim for 1700 in Lichess Blitz and 1450 in chess.com Rapid. New games
            sync on their own, or press Sync.
          </Column>
        </div>
      </div>
    </section>
  );
}
