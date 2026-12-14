import { Check, Lock } from "lucide-react";
import { Card } from "@/components/Card";
import { Mono } from "@/components/Mono";
import { cn } from "@/lib/utils";
import {
  stepStatus,
  STEPS,
  tally,
  type Progress,
  type Step,
  type StepStatus,
} from "./mastery";

function Standing({
  status,
  mastered,
  total,
}: {
  status: StepStatus;
  mastered: number;
  total: number;
}) {
  if (status === "current" || status === "open") {
    return (
      <Mono>
        {mastered} of {total}
      </Mono>
    );
  }
  const Icon = status === "done" ? Check : Lock;
  return (
    <span className="inline-flex items-center gap-1.5">
      <Icon aria-hidden="true" className="size-[15px] shrink-0" />
      {status === "done" ? "Mastered" : "Locked"}
    </span>
  );
}

function detail(step: Step, status: StepStatus, number: number) {
  if (status === "locked")
    return `${step.sub}. Opens after step ${number - 1}.`;
  if (status === "current") return `${step.sub}. You are here.`;
  return step.sub;
}

export function PathCard({ progress }: { progress: Progress }) {
  const statuses = STEPS.map((step) => stepStatus(progress, step.id));
  const here = statuses.indexOf("current");
  const done = statuses.filter((status) => status === "done").length;

  return (
    <Card
      as="section"
      aria-labelledby="board-vision-path"
      className="lg:col-span-5"
    >
      <div className="flex items-baseline justify-between gap-4">
        <h2
          id="board-vision-path"
          className="text-card-title lg:text-[1.25rem]"
        >
          Your path
        </h2>
        <p className="text-small whitespace-nowrap text-muted">
          {done} of {STEPS.length} mastered
        </p>
      </div>
      <ol className="mt-3">
        {STEPS.map((step, at) => {
          const status = statuses[at]!;
          const number = at + 1;
          const table = progress.steps[step.id];
          return (
            <li
              key={step.id}
              aria-current={status === "current" ? "step" : undefined}
              className={cn(
                "grid grid-cols-[1.25rem_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5 border-t border-line py-3.5",
                status === "current" &&
                  "-mx-3 rounded-sm border-t-transparent bg-ground px-3",
                at === here + 1 && "border-t-transparent",
              )}
            >
              <Mono aria-hidden="true" className="text-small text-muted">
                {number}
              </Mono>
              <div>
                <p
                  className={cn(
                    "font-medium",
                    status === "locked" && "text-muted",
                  )}
                >
                  <span className="sr-only">Step {number}: </span>
                  {step.title}
                </p>
                <p className="text-small text-muted">
                  {detail(step, status, number)}
                </p>
              </div>
              <p
                className={cn(
                  "text-right text-small whitespace-nowrap",
                  status === "locked" && "text-muted",
                )}
              >
                <Standing
                  status={status}
                  mastered={tally(table).mastered}
                  total={Object.keys(table).length}
                />
              </p>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
