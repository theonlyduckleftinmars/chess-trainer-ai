import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { notice } from "@/components/printStyles";
import { cn } from "@/lib/utils";

export function ErrorMark() {
  return (
    <CircleAlert aria-hidden="true" className="mt-[0.2em] size-4 shrink-0" />
  );
}

export function ErrorLine({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className={cn(
        notice,
        "flex items-start gap-2 border-destructive py-2 text-sm font-medium text-destructive",
      )}
    >
      <ErrorMark />
      {children}
    </p>
  );
}
