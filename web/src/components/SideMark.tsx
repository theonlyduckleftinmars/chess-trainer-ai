import { cn } from "@/lib/utils";
import type { Color } from "@/lib/vocab";

export function SideMark({
  side,
  className,
}: {
  side: Color;
  className?: string;
}) {
  return (
    <span
      aria-hidden="true"
      data-slot="side-mark"
      className={cn(
        "size-3 shrink-0 border-[1.5px] border-current",
        side === "white" ? "bg-piece-white" : "bg-piece-black",
        className,
      )}
    />
  );
}
