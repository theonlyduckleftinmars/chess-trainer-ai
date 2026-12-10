import type { FlaggedMove } from "@/lib/endpoints";

const share = (move: { san: string; pct: number }) =>
  `${move.san} (${move.pct}%)`;

export function HumanLine({
  moves,
  rating,
}: {
  moves: FlaggedMove["human_moves"];
  rating: number | null;
}) {
  const [top, ...rest] = moves ?? [];
  if (!top || rating === null) return null;
  const others = rest.filter((move) => move.pct > 0);

  return (
    <p className="border-t border-spot/40 bg-accent px-4 py-3 text-spot">
      Players near your goal ({rating}) most often play{" "}
      <strong className="font-extrabold">{top.san}</strong> ({top.pct}%).
      {others.length > 0 && ` Also ${others.map(share).join(", ")}.`}
    </p>
  );
}
