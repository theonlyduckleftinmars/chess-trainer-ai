import { Check } from "lucide-react";
import { Mono } from "@/components/Mono";
import { cn } from "@/lib/utils";

export const STEPS = [
  { title: "Link your games", line: "We'll import your newest rated games." },
  {
    title: "Set a goal",
    line: "Your goal decides which mistakes we point out.",
  },
  {
    title: "First reviews",
    line: "We review your newest games. This takes a few minutes.",
  },
] as const;

export type StepState = "done" | "skipped" | "current" | "later";

export const stepHeading = (step: number) =>
  `Step ${step} of ${STEPS.length}: ${STEPS[step - 1].title}`;

export function Steps({ states }: { states: readonly StepState[] }) {
  return (
    <ol
      role="list"
      className="mb-6 grid border-t border-line-strong sm:grid-cols-3"
    >
      {STEPS.map(({ title, line }, index) => {
        const state = states[index];
        return (
          <li
            key={title}
            aria-current={state === "current" ? "step" : undefined}
            className="grid grid-cols-[2rem_1fr] gap-x-2 border-b border-line py-3 sm:border-b-0 sm:border-l sm:px-3 sm:first:border-l-0 sm:first:pl-0"
          >
            <Mono
              aria-hidden="true"
              className={cn(
                "row-span-3 text-title leading-none",
                state === "current" ? "text-cobalt" : "text-muted",
              )}
            >
              {index + 1}
            </Mono>
            <span className="font-medium">{title}</span>
            <span className="text-small text-muted">{line}</span>
            {(state === "done" || state === "skipped") && (
              <span className="mt-1 inline-flex items-center gap-1 text-small font-medium">
                {state === "done" && (
                  <Check
                    aria-hidden="true"
                    strokeWidth={1.75}
                    className="size-4"
                  />
                )}
                {state === "done" ? "Done" : "Skipped"}
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}
