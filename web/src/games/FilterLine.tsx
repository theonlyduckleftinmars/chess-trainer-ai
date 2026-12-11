import { Link } from "@tanstack/react-router";
import { notice } from "@/components/printStyles";
import type { GameFilter } from "@/lib/gameFilter";
import { textLink } from "@/lib/utils";
import { colorNames, siteNames, timeClassLabel } from "@/lib/vocab";

function openingFamily(name: string) {
  return name.split(":")[0];
}

export function hasFilter(filter: GameFilter) {
  return Object.values(filter).some((value) => value !== undefined);
}

function description(filter: GameFilter, openingName: string | undefined) {
  return [
    filter.opening && openingName && openingFamily(openingName),
    filter.color && `playing ${colorNames[filter.color]}`,
    filter.site && siteNames[filter.site],
    filter.time_class && timeClassLabel(filter.site, filter.time_class),
  ]
    .filter(Boolean)
    .join(", ");
}

export function FilterLine({
  filter,
  openingName,
  empty,
}: {
  filter: GameFilter;
  openingName: string | undefined;
  empty: boolean;
}) {
  return (
    <p className={notice}>
      {empty
        ? "No games match this filter."
        : `Filtered by: ${description(filter, openingName) || "this opening"}`}{" "}
      <Link
        to="/games"
        activeOptions={{ exact: true }}
        className={textLink}
        onClick={(event) =>
          event.currentTarget.closest("main")?.querySelector("h1")?.focus()
        }
      >
        Show all games
      </Link>
    </p>
  );
}
