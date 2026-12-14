import { useId, type ReactNode } from "react";
import { SeverityMark } from "@/components/SeverityMark";
import { sectionTitle } from "@/components/printStyles";
import type { FlaggedMove } from "@/lib/endpoints";
import { keyRowsFor, severitiesIn } from "./position";

function ArrowSwatch({ className }: { className: string }) {
  return (
    <span
      aria-hidden="true"
      className="grid h-5 w-9 shrink-0 place-items-center rounded-[2px] border border-square-dark/60 bg-square-light"
    >
      <svg
        focusable="false"
        width="22"
        height="10"
        viewBox="0 0 22 10"
        className={className}
      >
        <path d="M1 5h14" strokeWidth="3" strokeLinecap="round" />
        <polygon points="21,5 14,1 14,9" stroke="none" />
      </svg>
    </span>
  );
}

function Row({ swatch, children }: { swatch: ReactNode; children: ReactNode }) {
  return (
    <li className="inline-flex items-center gap-2">
      {swatch}
      {children}
    </li>
  );
}

export function ReviewKey({
  mistakes,
  className,
}: {
  mistakes: readonly FlaggedMove[];
  className?: string;
}) {
  const headingId = useId();
  const rows = keyRowsFor(mistakes);
  if (rows.length === 0) return null;

  return (
    <section aria-labelledby={headingId} className={className}>
      <h2 id={headingId} className={sectionTitle}>
        Board key
      </h2>
      <ul className="mt-2 flex flex-wrap gap-x-6 gap-y-2 text-small">
        <Row
          swatch={
            <ArrowSwatch className="fill-arrow-better stroke-arrow-better" />
          }
        >
          Better move
        </Row>
        {rows.includes("goal") && (
          <Row
            swatch={
              <ArrowSwatch className="fill-arrow-goal stroke-arrow-goal" />
            }
          >
            Players near your goal
          </Row>
        )}
        <Row
          swatch={
            <span
              aria-hidden="true"
              className="size-3.5 shrink-0 rounded-[2px] border border-square-dark/60 bg-last-move-key"
            />
          }
        >
          Your move
        </Row>
        {severitiesIn(mistakes)
          .toReversed()
          .map((severity) => (
            <li key={severity}>
              <SeverityMark severity={severity} className="font-normal" />
            </li>
          ))}
      </ul>
    </section>
  );
}
