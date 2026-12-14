import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { CREDIT } from "@/components/Footer";
import { APP_NAME } from "@/lib/appName";
import { cn, focusRing } from "@/lib/utils";
import { CheckerMark } from "./Marks";
import { inverseBand, inverseRing, wrap } from "./styles";

const PRODUCT = [
  ["Puzzles", "from-your-games"],
  ["Weak spots", "weak-spots"],
  ["Review", "every-move"],
] as const;

const link = cn(
  "inline-flex min-h-11 items-center rounded-sm hover:underline",
  focusRing,
  inverseRing,
);

function Column({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div>
      <h3 className="mb-2 text-small font-normal text-inverse-muted">
        {title}
      </h3>
      <ul>{children}</ul>
    </div>
  );
}

export function Closing() {
  return (
    <section
      aria-labelledby="closing-heading"
      className={cn(inverseBand, "pt-16 pb-8 sm:pt-24")}
    >
      <div className={cn(wrap, "@container grid gap-16")}>
        <div className="grid gap-8">
          <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-6">
            <div className="grid max-w-[760px] gap-4">
              <h2 id="closing-heading" className="text-headline text-balance">
                Review your next game against your goal
              </h2>
              <p className="text-lg text-inverse-muted lg:text-xl">
                Free for Lichess and chess.com players.
              </p>
            </div>
            <Button
              asChild
              className={cn(
                "bg-(color:--on-band) text-inverse-ground not-disabled:not-aria-disabled:hover:bg-(color:--on-band)/90 max-sm:w-full",
                inverseRing,
              )}
            >
              <Link to="/" hash="import">
                Import my games
                <ArrowGlyph />
              </Link>
            </Button>
          </div>
          <p
            aria-hidden="true"
            className="text-[calc(100cqw/5.75)] leading-[1.08] tracking-[-0.04em]"
          >
            {APP_NAME}
          </p>
        </div>
        <div className="grid gap-12">
          <div className="grid gap-x-6 gap-y-10 sm:grid-cols-[1fr_auto_auto] sm:gap-x-16">
            <div className="grid content-start gap-4">
              <Link
                to="/"
                className={cn(
                  link,
                  "w-fit gap-2 text-xl font-medium tracking-[-0.02em]",
                )}
              >
                <CheckerMark />
                {APP_NAME}
              </Link>
              <p className="max-w-[30ch] text-lg text-inverse-muted max-sm:hidden">
                Game review, puzzles and weak spots from your own games.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-x-6 gap-y-10 sm:contents">
              <Column title="Product">
                {PRODUCT.map(([name, hash]) => (
                  <li key={hash}>
                    <Link to="/" hash={hash} className={link}>
                      {name}
                    </Link>
                  </li>
                ))}
              </Column>
              <Column title="Help">
                <li>
                  <Link to="/" hash="faq" className={link}>
                    Questions
                  </Link>
                </li>
                <li>
                  <Link to="/sign-in" className={link}>
                    Sign in
                  </Link>
                </li>
              </Column>
            </div>
          </div>
          <div className="flex flex-wrap justify-between gap-x-8 gap-y-3 border-t border-inverse-surface pt-6 text-small text-inverse-muted">
            <span>
              &copy; {new Date().getFullYear()} {APP_NAME}
            </span>
            <div className="grid max-w-[60ch] gap-1 sm:text-right">
              <p>{CREDIT}</p>
              <p>
                Lichess and chess.com marks: Simple Icons (CC0). Product names
                and logos are trademarks of their owners.
              </p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
