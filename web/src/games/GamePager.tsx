import type { MouseEvent } from "react";
import {
  Pagination,
  PaginationContent,
  PaginationItem,
  PaginationNext,
  PaginationPrevious,
} from "@/components/ui/pagination";
import type { GameList } from "./useGameList";

export function pageLink(
  target: number,
  focusOnArrival: (page: number) => void,
) {
  return {
    to: "/games" as const,
    search: (previous: Record<string, unknown>) => ({
      ...previous,
      page: target === 1 ? undefined : target,
    }),
    onClick: (event: MouseEvent) => {
      const plain = !(
        event.button ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      );
      if (plain) focusOnArrival(target);
    },
  };
}

export function GamePager({ list }: { list: GameList }) {
  const { page, lastPage, focusOnArrival } = list;
  return (
    <Pagination aria-label="Pages of your games">
      <PaginationContent>
        <PaginationItem className="col-start-1 row-start-1">
          <PaginationPrevious
            disabled={page <= 1}
            {...pageLink(Math.max(1, page - 1), focusOnArrival)}
          />
        </PaginationItem>
        <PaginationItem className="col-span-2 row-start-2 text-center sm:col-span-1 sm:col-start-2 sm:row-start-1">
          <p className="text-sm tabular-nums">
            Page {page} of {lastPage}
          </p>
        </PaginationItem>
        <PaginationItem className="col-start-2 row-start-1 justify-self-end sm:col-start-3">
          <PaginationNext
            disabled={page >= lastPage}
            {...pageLink(Math.min(lastPage, page + 1), focusOnArrival)}
          />
        </PaginationItem>
      </PaginationContent>
    </Pagination>
  );
}
