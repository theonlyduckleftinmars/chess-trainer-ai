import { useEffect, useRef } from "react";
import { notice } from "@/components/printStyles";
import { APP_NAME } from "@/lib/appName";
import { useShownOnce } from "@/lib/useShownOnce";
import { cn } from "@/lib/utils";
import { Demo } from "./Demo";
import { Entrance, Rise, RiseWords, Settle } from "./HeroMotion";
import { ImportForm } from "./ImportForm";
import { grid12, lead, wrap } from "./styles";

const TITLE = "Game review for chess.com and Lichess";
const accountDeleted = "Your account and data were deleted.";

function HeroHeading() {
  const ref = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    document.title = APP_NAME;
    ref.current?.focus();
  }, []);

  return (
    <h1
      id="hero-heading"
      ref={ref}
      tabIndex={-1}
      className="text-display text-balance outline-none"
    >
      <RiseWords text={TITLE} />
    </h1>
  );
}

export function Hero() {
  const deleted = useShownOnce("accountDeleted");

  return (
    <Entrance>
      <section
        aria-labelledby="hero-heading"
        className="flex pt-8 pb-16 sm:min-h-[calc(100svh-4.5rem)] sm:items-center sm:pt-12 sm:pb-24"
      >
        <div className={cn(wrap, grid12, "items-center")}>
          <div className="grid content-center gap-6 lg:col-span-5">
            {deleted && (
              <p role="status" className={cn(notice, "w-fit")}>
                {accountDeleted}
              </p>
            )}
            <HeroHeading />
            <Rise order={0}>
              <p className={cn(lead, "max-w-[42ch]")}>
                Free. Set a goal rating, like 1700 in blitz, and Stockfish
                checks every move against it. Flagged moves get a plain
                explanation and come back as puzzles.
              </p>
            </Rise>
            <Rise order={1}>
              <ImportForm />
            </Rise>
          </div>
          <Settle className="lg:col-span-6 lg:col-start-7">
            <Demo />
          </Settle>
        </div>
      </section>
    </Entrance>
  );
}
