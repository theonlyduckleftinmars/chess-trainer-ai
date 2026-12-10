import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { APP_NAME } from "@/lib/appName";
import { cn, frame } from "@/lib/utils";
import {
  GamesExcerpt,
  GoalExcerpt,
  MistakeExcerpt,
  OpeningsExcerpt,
} from "./Excerpts";

const CHAPTERS = [
  { id: "link-account", name: "Link your account" },
  { id: "set-goal", name: "Set a goal" },
  { id: "review-games", name: "Review your games" },
  { id: "know-openings", name: "Know your openings" },
] as const;

const band = cn(frame(true), "grid gap-x-6 gap-y-6 py-12 sm:py-16");
const text = "max-w-[65ch] text-lg text-muted-foreground";
const twelve = "lg:grid-cols-12";
const copy = "grid content-start gap-4 lg:col-span-4";

function Title({ no, children }: { no: number; children: string }) {
  return (
    <h2 className="flex items-baseline gap-3 text-[1.75rem] leading-[1.15] font-bold font-stretch-[80%]">
      <span
        aria-hidden="true"
        className="font-[850] text-spot font-stretch-[68%]"
      >
        {no}
      </span>
      {children}
    </h2>
  );
}

function Part({
  no,
  children,
}: {
  no: number;
  children: [ReactNode, ReactNode];
}) {
  const { id, name } = CHAPTERS[no - 1];
  return (
    <div id={id} className="grid content-start gap-4">
      <Title no={no}>{name}</Title>
      <p className={text}>{children[0]}</p>
      {children[1]}
    </div>
  );
}

export function Contents() {
  return (
    <section
      aria-labelledby="contents-heading"
      className={cn(
        frame(true),
        "grid gap-x-6 gap-y-4 pt-12 pb-8 sm:pt-16",
        twelve,
      )}
    >
      <h2
        id="contents-heading"
        className="text-4xl leading-none font-extrabold font-stretch-[68%] lg:col-span-3"
      >
        How it works
      </h2>
      <ol className="grid grid-cols-2 border-t-2 border-foreground sm:grid-cols-4 lg:col-span-9">
        {CHAPTERS.map(({ id, name }, index) => (
          <li
            key={id}
            className="border-l first:border-l-0 max-sm:[&:nth-child(3)]:border-l-0 max-sm:[&:nth-child(n+3)]:border-t"
          >
            <Link
              to="/"
              hash={id}
              className="group grid h-full content-start gap-2 p-4 focus-visible:-outline-offset-4 focus-visible:outline-2"
            >
              <span
                aria-hidden="true"
                className="text-4xl leading-none font-[850] text-spot font-stretch-[68%]"
              >
                {index + 1}
              </span>
              <span className="text-lg font-bold group-hover:text-spot group-hover:underline">
                {name}
              </span>
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function Chapters() {
  return (
    <>
      <section className={cn(band, "border-t sm:grid-cols-2 sm:gap-x-12")}>
        <Part no={1}>
          {[
            `Type your chess.com or Lichess username. ${APP_NAME} imports your newest rated games, and Sync brings in new ones.`,
            <GamesExcerpt key="games" />,
          ]}
        </Part>
        <Part no={2}>
          {[
            "Tell it where you are and where you want to be. Every review is judged against that number, not against a perfect engine.",
            <GoalExcerpt key="goal" />,
          ]}
        </Part>
      </section>
      <section
        id={CHAPTERS[2].id}
        className={cn(band, "items-start border-t", twelve)}
      >
        <div className={copy}>
          <Title no={3}>{CHAPTERS[2].name}</Title>
          <p className={text}>
            Stockfish checks every move. {APP_NAME} keeps the ones that cost you
            at your goal, says why in plain words, and shows what players near
            your goal most often play instead.
          </p>
        </div>
        <div className="lg:col-span-7 lg:col-start-5">
          <MistakeExcerpt />
        </div>
      </section>
      <section
        id={CHAPTERS[3].id}
        className={cn(band, "items-start border-t", twelve)}
      >
        <div className={copy}>
          <Title no={4}>{CHAPTERS[3].name}</Title>
          <p className={text}>
            See every opening you play as White and as Black, how often you win,
            and where you leave the named lines.
          </p>
        </div>
        <div className="lg:col-span-8">
          <OpeningsExcerpt />
        </div>
      </section>
    </>
  );
}
