import { SiteMark } from "@/landing/Marks";
import type { Site } from "@/lib/vocab";

const TINT = {
  lichess: "text-board-ink",
  chesscom: "text-chesscom",
} as const satisfies Record<Site, string>;

export function SiteTile({ site }: { site: Site }) {
  return (
    <span
      aria-hidden="true"
      className="grid size-6 shrink-0 place-items-center rounded-tile border border-ink/12 bg-piece-white"
    >
      <SiteMark site={site} className={`size-4 ${TINT[site]}`} />
    </span>
  );
}
