import { Check } from "lucide-react";
import type { ReactNode } from "react";
import { Card } from "@/components/Card";
import { mono } from "@/components/Mono";
import { cn } from "@/lib/utils";
import { ICON_STROKE } from "@/review/styles";
import type { Feedback } from "./feedback";

function Segments({ at, total }: { at: number; total: number }) {
  return (
    <div
      aria-hidden="true"
      className="grid auto-cols-fr grid-flow-col gap-1"
      data-testid="segments"
    >
      {Array.from({ length: total }, (_, index) => (
        <i
          key={index}
          data-state={index < at ? "done" : index === at ? "current" : "ahead"}
          className={cn(
            "h-1.5 rounded-full bg-line",
            index < at && "bg-ink",
            index === at && "shadow-[inset_0_0_0_1.5px_var(--ink)]",
          )}
        />
      ))}
    </div>
  );
}

function FeedbackLine({ feedback }: { feedback: Feedback }) {
  return (
    <p
      aria-hidden="true"
      className="flex min-h-[2.625rem] items-start gap-2 text-small text-muted sm:min-h-[1.375rem]"
    >
      {feedback.ok && (
        <Check
          aria-hidden="true"
          strokeWidth={ICON_STROKE}
          className="mt-[3px] size-[15px] shrink-0 text-ink"
        />
      )}
      <span>
        {feedback.parts.map((part, index) =>
          typeof part === "string" ? (
            part
          ) : "square" in part ? (
            <b key={index} className={cn(mono, "font-medium text-ink")}>
              {part.square}
            </b>
          ) : (
            <b key={index} className="font-medium text-ink">
              {part.strong}
            </b>
          ),
        )}
      </span>
    </p>
  );
}

export function SessionHud({
  label,
  at,
  total,
  feedback,
  say,
  context,
  children,
}: {
  label: ReactNode;
  at: number;
  total: number;
  feedback: Feedback;
  say: string;
  context?: ReactNode;
  children?: ReactNode;
}) {
  const shown = Math.min(at, total - 1) + 1;
  return (
    <Card
      as="section"
      aria-label="This session"
      className="grid gap-4 max-sm:gap-1.5 max-sm:px-4 max-sm:py-2.5"
    >
      <div className="flex items-end justify-between gap-x-6 gap-y-4">
        <div>
          <p className="text-small leading-[1.3] font-medium text-muted">
            {label}
          </p>
          {children}
        </div>
        <dl className="shrink-0 text-right">
          <dt className="text-label text-muted">Prompt</dt>
          <dd
            className={cn(
              mono,
              "text-2xl/[1.25] font-medium tracking-[-0.02em] whitespace-nowrap max-sm:text-xl",
            )}
          >
            {shown} of {total}
          </dd>
        </dl>
      </div>
      {context}
      <Segments at={at} total={total} />
      <FeedbackLine feedback={feedback} />
      <p role="status" className="sr-only">
        {say}
      </p>
    </Card>
  );
}
