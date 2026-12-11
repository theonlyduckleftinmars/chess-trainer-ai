import { cn, frame } from "@/lib/utils";

const CREDIT =
  "Reviews by Stockfish, human moves and bots by Maia-2, opening names from Lichess (CC0).";

export function Footer({ wide = false }: { wide?: boolean }) {
  return (
    <footer
      className={cn(
        "border-t pt-6 pb-8 text-sm text-muted-foreground",
        frame(wide),
      )}
    >
      <p>{CREDIT}</p>
    </footer>
  );
}
