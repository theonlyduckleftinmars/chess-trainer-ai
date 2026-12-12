import { Check, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { ErrorMark } from "@/components/ErrorLine";
import { errorText } from "@/components/printStyles";
import type { Puzzle } from "@/lib/puzzles";
import { cn } from "@/lib/utils";
import { useReducedMotion } from "@/review/useReducedMotion";
import type { Session } from "./session";
import { RESULT_ID } from "./settle";
import { hintText, resultOf, type Tone } from "./words";

const HINTS = [1, 2] as const;
const ICON = "mt-[0.2em] size-4 shrink-0";

function Mark({ tone }: { tone: Tone }) {
  if (tone === "good") return <Check aria-hidden="true" className={ICON} />;
  if (tone === "wrong") return <X aria-hidden="true" className={ICON} />;
  return <ErrorMark />;
}

export function Status({
  puzzle,
  session,
  checking,
  held,
}: {
  puzzle: Puzzle;
  session: Session;
  checking: boolean;
  held: boolean;
}) {
  const result = session.last && resultOf(session.last);
  const line = useRef<HTMLParagraphElement>(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    if (held) return;
    line.current?.scrollIntoView({
      block: "nearest",
      behavior: reducedMotion ? "instant" : "smooth",
    });
  }, [session.tries, reducedMotion]);

  return (
    <div role="status" aria-atomic="false" className="grid gap-2">
      {HINTS.filter((hint) => session.hints >= hint).map((hint) => (
        <p key={hint}>
          <strong className="font-extrabold">Hint {hint}:</strong>{" "}
          {hintText(puzzle, hint)}
        </p>
      ))}
      {result && (
        <p
          ref={line}
          id={RESULT_ID}
          key={session.tries}
          className={cn(
            "scroll-mb-4",
            result.tone === "good"
              ? "flex items-start gap-2 font-semibold"
              : errorText,
          )}
        >
          <Mark tone={result.tone} />
          {result.text}
        </p>
      )}
      {checking && <p className="font-semibold">Checking your move...</p>}
    </div>
  );
}
