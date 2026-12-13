import { Chess } from "chess.js";
import { Check, X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { ErrorMark } from "@/components/ErrorLine";
import { errorText } from "@/components/printStyles";
import { Mono } from "@/components/Mono";
import type { Puzzle } from "@/lib/puzzles";
import { useReducedMotion } from "@/review/useReducedMotion";
import { tryMove } from "@/review/position";
import { Settle } from "./motion";
import type { Session } from "./session";
import { hintText, resultOf } from "./words";

const HINTS = [1, 2] as const;
const WRONG_RISE = 6;

function sentences(text: string) {
  const at = text.indexOf(". ");
  return at < 0
    ? { lead: text, rest: "" }
    : { lead: text.slice(0, at + 1), rest: text.slice(at + 2) };
}

function Hints({ puzzle, count }: { puzzle: Puzzle; count: number }) {
  return (
    <div className="grid gap-1 rounded-md bg-ground px-4 py-3">
      {HINTS.filter((hint) => count >= hint).map((hint) => (
        <p key={hint}>
          <strong className="font-semibold">Hint {hint}:</strong>{" "}
          {hintText(puzzle, hint)}
        </p>
      ))}
    </div>
  );
}

function WrongTry({
  puzzle,
  session,
  text,
}: {
  puzzle: Puzzle;
  session: Session;
  text: string;
}) {
  const { lead, rest } = sentences(text);
  const san = tryMove(new Chess(puzzle.fen), session.tried)?.san;

  return (
    <Settle
      rise={WRONG_RISE}
      className="grid grid-cols-[1.25rem_minmax(0,1fr)] gap-3 rounded-md border border-[color-mix(in_oklab,var(--coral-text)_40%,var(--line))] bg-[color-mix(in_oklab,var(--coral-text)_6%,var(--paper))] p-4"
    >
      <X aria-hidden="true" className="mt-0.5 size-5 text-error-ink" />
      <div>
        {san && (
          <p className="text-small text-muted">
            Try {session.wrongTries}: <Mono>{san}</Mono>
          </p>
        )}
        <p>
          <strong className="font-semibold">{lead}</strong> {rest}
        </p>
      </div>
    </Settle>
  );
}

function Line({
  tone,
  children,
}: {
  tone: "good" | "unchecked";
  children: ReactNode;
}) {
  return tone === "good" ? (
    <p className="flex items-start gap-2 font-semibold">
      <Check aria-hidden="true" className="mt-[0.2em] size-4 shrink-0" />
      {children}
    </p>
  ) : (
    <p className={errorText}>
      <ErrorMark />
      {children}
    </p>
  );
}

export function Status({
  puzzle,
  session,
  checking,
}: {
  puzzle: Puzzle;
  session: Session;
  checking: boolean;
}) {
  const result = session.last && resultOf(session.last);
  const line = useRef<HTMLDivElement>(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    line.current?.scrollIntoView({
      block: "nearest",
      behavior: reducedMotion ? "instant" : "smooth",
    });
  }, [session.tries, reducedMotion]);

  return (
    <div
      role="status"
      aria-atomic="false"
      className="mb-4 grid gap-4 empty:mb-0"
    >
      {result && (
        <div ref={line} key={session.tries} className="scroll-mb-4">
          {result.tone === "wrong" ? (
            <WrongTry puzzle={puzzle} session={session} text={result.text} />
          ) : (
            <Line tone={result.tone}>{result.text}</Line>
          )}
        </div>
      )}
      {session.hints > 0 && <Hints puzzle={puzzle} count={session.hints} />}
      {checking && <p className="font-semibold">Checking your move...</p>}
    </div>
  );
}
