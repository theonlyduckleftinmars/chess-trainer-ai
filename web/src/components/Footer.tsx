import { cn, frame } from "@/lib/utils";

const CREDIT =
  "Reviews by Stockfish, human moves and bots by Maia-2, opening names from Lichess (CC0).";

export function Footer({
  wide = false,
  clearTabBar = false,
}: {
  wide?: boolean;
  clearTabBar?: boolean;
}) {
  return (
    <footer
      className={cn(
        "border-t pt-6 pb-8 text-sm text-muted-foreground",
        frame(wide),
        clearTabBar &&
          "max-lg:pb-[calc(2rem+var(--tab-bar-height)+env(safe-area-inset-bottom))] print:pb-8",
      )}
    >
      <p>{CREDIT}</p>
    </footer>
  );
}
