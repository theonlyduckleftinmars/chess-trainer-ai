import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { focusRing } from "@/lib/utils";

export function Disclosure({
  summary,
  children,
}: {
  summary: ReactNode;
  children: ReactNode;
}) {
  return (
    <details className="group">
      <summary
        className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-sm font-medium text-ink ${focusRing}`}
      >
        <ChevronRight
          aria-hidden="true"
          strokeWidth={1.75}
          className="size-5 text-muted group-open:rotate-90"
        />
        {summary}
      </summary>
      {children}
    </details>
  );
}
