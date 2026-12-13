import { Card } from "@/components/Card";
import { cn, focusRing } from "@/lib/utils";
import { grid12, lead, sandFrame, screen, wrap } from "./styles";

const QUESTIONS = [
  [
    "What does Chess Coach cost?",
    "Nothing. Imports, reviews, explanations and puzzles are free.",
  ],
  [
    "Which sites can I import games from?",
    "Lichess and chess.com, by username. Link one or both.",
  ],
  [
    "Does the review explain every move?",
    "No. Stockfish checks every move; only the flagged ones get a plain explanation.",
  ],
  [
    "How do review goals work?",
    "One goal rating per site and time control. Moves are flagged at that level.",
  ],
  [
    "Do new games come in by themselves?",
    "Yes, after the first import. Sync brings them in now.",
  ],
  [
    "Can I export or delete my Chess Coach data?",
    "Yes. Settings has Download my data and Delete my account.",
  ],
] as const;

const quiet =
  "inline-flex min-h-11 items-center px-2 text-small font-medium underline decoration-line-strong underline-offset-4";

function DataPanel() {
  return (
    <Card
      role="group"
      aria-label="The Your data part of Settings: export your account and data, or delete them"
      className="w-full p-0"
    >
      <p className="border-b border-line px-4 pt-3.5 pb-2.5 text-small font-medium">
        Your data
      </p>
      <p className="px-4 pt-3 text-small text-muted">
        The download is a file with your chess accounts, goals, games, reviews
        and syncs.
      </p>
      <div aria-hidden="true" className="flex flex-wrap gap-2 px-2 pt-2 pb-4">
        <span className={quiet}>Download my data</span>
        <span className={cn(quiet, "text-error-ink")}>Delete my account</span>
      </div>
    </Card>
  );
}

export function Faq() {
  return (
    <section id="faq" aria-labelledby="faq-heading" className={screen}>
      <div className={cn(wrap, grid12, "items-start")}>
        <div className="lg:col-span-5">
          <h2 id="faq-heading" className="text-headline text-balance">
            Questions
          </h2>
          <p className={cn(lead, "mt-4 text-muted")}>
            What players ask before they import.
          </p>
          <div className={cn(sandFrame, "mt-8 max-lg:hidden")}>
            <DataPanel />
          </div>
        </div>
        <div className="lg:col-span-6 lg:col-start-7">
          {QUESTIONS.map(([question, answer], index) => (
            <details
              key={question}
              name="faq"
              open={index === 0}
              className="group border-b border-line"
            >
              <summary
                className={cn(
                  "flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 rounded-sm py-4 text-lg font-medium lg:text-xl [&::-webkit-details-marker]:hidden",
                  focusRing,
                )}
              >
                {question}
                <span
                  aria-hidden="true"
                  className="font-mono text-xl text-muted group-open:hidden"
                >
                  +
                </span>
                <span
                  aria-hidden="true"
                  className="hidden font-mono text-xl text-muted group-open:inline"
                >
                  −
                </span>
              </summary>
              <p className="max-w-[64ch] pb-5 text-ink">{answer}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
