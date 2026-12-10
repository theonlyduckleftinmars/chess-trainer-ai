import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { displayFigure } from "./styles";

const plate = "bg-paper border-t-[3px] border-foreground px-4 py-4 sm:px-6";
const note = "text-sm text-muted-foreground";

function Mark({ kind }: { kind: "mistake" | "blunder" }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "size-2.5 flex-none bg-destructive",
        kind === "mistake" ? "rounded-full" : "rotate-45 rounded-[1px]",
      )}
    />
  );
}

function Count({
  kind,
  children,
}: {
  kind: "mistake" | "blunder";
  children: string;
}) {
  return (
    <span className="inline-flex items-center gap-1.5 font-semibold">
      <Mark kind={kind} />
      {children}
    </span>
  );
}

function Row({ result, children }: { result: string; children: ReactNode }) {
  return (
    <li className="grid grid-cols-[3rem_minmax(0,1fr)] items-baseline gap-x-3 gap-y-1 border-t py-2 text-sm">
      <b>{result}</b>
      {children}
    </li>
  );
}

export function GamesExcerpt() {
  return (
    <figure aria-label="Example of the game list" className={plate}>
      <p className={cn(note, "pb-2")}>chess.com: imported 2 min ago</p>
      <ul>
        <Row result="Won">
          <span>as White · Blitz · 1436 vs 1506</span>
          <span className="col-start-2 flex flex-wrap gap-x-3 gap-y-1">
            <Count kind="mistake">1 mistake</Count>
            <Count kind="blunder">1 blunder</Count>
          </span>
        </Row>
        <Row result="Lost">
          <span>as Black · Blitz · 1429 vs 1452</span>
          <span className="col-start-2 text-muted-foreground">Reviewing…</span>
        </Row>
        <Row result="Draw">
          <span>as White · Blitz · 1431 vs 1440</span>
          <span className="col-start-2 text-muted-foreground">
            Not reviewed
          </span>
        </Row>
      </ul>
      <figcaption className={cn(note, "pt-2")}>
        Example. Games and ratings are made up.
      </figcaption>
    </figure>
  );
}

export function GoalExcerpt() {
  return (
    <figure
      aria-label="Example of a goal"
      className={cn(plate, "grid gap-2 border-spot")}
    >
      <p className="text-[1.375rem] font-semibold">
        <span className="mr-2 text-lg font-extrabold tracking-[0.04em] text-spot uppercase font-stretch-[68%]">
          Goal
        </span>{" "}
        chess.com Blitz 1436 to{" "}
        <span className={cn(displayFigure, "text-4xl text-spot")}>1700</span>
      </p>
      <figcaption className={note}>Example.</figcaption>
    </figure>
  );
}

export function MistakeExcerpt() {
  return (
    <figure
      aria-label="Example of a reviewed mistake"
      className={cn(plate, "grid gap-2 sm:py-6")}
    >
      <div className="grid grid-cols-[3.5rem_minmax(0,1fr)] gap-x-3">
        <p
          aria-hidden="true"
          className={cn(
            displayFigure,
            "text-center text-[3.5rem] leading-[0.9] text-destructive",
          )}
        >
          ??
        </p>
        <div className="grid content-start gap-3">
          <p className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 text-[1.375rem] leading-tight font-bold">
            <span>Move 15: you played Nxc6</span>
            <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-destructive">
              <Mark kind="blunder" />
              Blunder
            </span>
          </p>
          <p>
            This move leaves your knight on c6 to be taken by a pawn. Better was
            d3.
          </p>
          <p className="text-sm text-muted-foreground">
            Winning chances: <b className="text-base text-foreground">74%</b> to{" "}
            <b className="text-base text-foreground">50%</b>
          </p>
        </div>
      </div>
      <figcaption className={note}>
        Example. The move and the winning chances are made up.
      </figcaption>
    </figure>
  );
}

const rows = [
  ["Italian Game", 18, "56%", "61%"],
  ["Ruy Lopez", 11, "45%", "50%"],
  ["Scotch Game", 6, "67%", "33%"],
] as const;

export function OpeningsExcerpt() {
  return (
    <figure aria-label="Example of the repertoire table">
      <table className="w-full border-t-2 border-foreground bg-paper text-sm">
        <thead>
          <tr className="border-b border-foreground text-right">
            <th scope="col" className="p-3 text-left font-semibold">
              As White
            </th>
            <th scope="col" className="p-3 font-semibold">
              Games
            </th>
            <th scope="col" className="p-3 font-semibold">
              Win rate
            </th>
            <th scope="col" className="p-3 font-semibold">
              Left named lines first
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, games, winRate, left]) => (
            <tr key={name} className="border-b text-right">
              <td className="p-3 text-left">{name}</td>
              <td className="p-3">{games}</td>
              <td className="p-3">{winRate}</td>
              <td className="p-3">{left}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <figcaption className={cn(note, "pt-2")}>
        Example. Numbers are made up.
      </figcaption>
    </figure>
  );
}
