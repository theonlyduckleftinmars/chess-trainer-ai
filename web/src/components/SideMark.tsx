import { cn } from "@/lib/utils";

export function SideMark({
  black,
  className,
}: {
  black: boolean;
  className?: string;
}) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "size-3 shrink-0 border-[1.5px] border-current",
        black ? "bg-piece-black" : "bg-piece-white",
        className,
      )}
    />
  );
}
