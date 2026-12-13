import { SeverityMark } from "@/components/SeverityMark";
import type { FlaggedMove } from "@/lib/endpoints";
import { severitiesIn } from "./position";

export function SeverityKey({
  mistakes,
}: {
  mistakes: readonly FlaggedMove[];
}) {
  const present = severitiesIn(mistakes);
  if (present.length === 0) return null;
  return (
    <ul aria-hidden="true" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      {present.map((severity) => (
        <li key={severity}>
          <SeverityMark severity={severity} />
        </li>
      ))}
    </ul>
  );
}
