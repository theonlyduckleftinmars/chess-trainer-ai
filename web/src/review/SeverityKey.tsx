import { shapes } from "@/games/Counts";
import type { FlaggedMove } from "@/lib/endpoints";
import { cn } from "@/lib/utils";
import { severityMark, severityName } from "./labels";
import { severitiesIn } from "./position";

export function SeverityKey({
  mistakes,
}: {
  mistakes: readonly FlaggedMove[];
}) {
  const present = severitiesIn(mistakes);
  if (present.length === 0) return null;
  return (
    <ul
      aria-hidden="true"
      className="flex flex-wrap gap-x-4 gap-y-1 text-sm font-[650] text-destructive"
    >
      {present.map((severity) => (
        <li key={severity} className="inline-flex items-center gap-1.5">
          <span
            className={cn(
              "size-2.5 shrink-0 border-2 border-current",
              shapes[severity],
            )}
          />
          <span className="font-extrabold font-stretch-[68%]">
            {severityMark[severity]}
          </span>
          {severityName(severity)}
        </li>
      ))}
    </ul>
  );
}
