import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";

export function Disclosure({
  summary,
  children,
}: {
  summary: ReactNode;
  children: ReactNode;
}) {
  return (
    <details className="group">
      <summary className="flex min-h-11 cursor-pointer items-center gap-2 rounded-md font-semibold outline-none focus-visible:ring-[3px] focus-visible:ring-ring">
        <ChevronRight
          aria-hidden="true"
          strokeWidth={1.75}
          className="size-5 group-open:rotate-90"
        />
        {summary}
      </summary>
      {children}
    </details>
  );
}
