import { Check, X } from "lucide-react";
import { ErrorMark } from "@/components/ErrorLine";
import { errorText } from "@/components/printStyles";
import type { Puzzle } from "@/lib/puzzles";
import type { Session } from "./session";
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
}: {
  puzzle: Puzzle;
  session: Session;
}) {
  const result = session.last && resultOf(session.last);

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
          key={session.tries}
          className={
            result.tone === "good"
              ? "flex items-start gap-2 font-semibold"
              : errorText
          }
        >
          <Mark tone={result.tone} />
          {result.text}
        </p>
      )}
    </div>
  );
}
