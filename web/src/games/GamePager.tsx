import type { MouseEvent } from "react";
import { Mono } from "@/components/Mono";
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
    <Pagination
      aria-label="Pages of your games"
      className="border-t border-line px-4 py-3 sm:px-6 sm:py-4"
    >
      <PaginationContent className="min-[22rem]:grid-cols-[auto_1fr_auto]">
        <PaginationItem className="col-start-1 row-start-1">
          <PaginationPrevious
            className="text-sm"
            disabled={page <= 1}
            {...pageLink(Math.max(1, page - 1), focusOnArrival)}
          />
        </PaginationItem>
        <PaginationItem className="col-span-2 row-start-2 text-center min-[22rem]:col-span-1 min-[22rem]:col-start-2 min-[22rem]:row-start-1">
          <p className="text-small text-muted">
            Page <Mono>{page}</Mono> of <Mono>{lastPage}</Mono>
          </p>
        </PaginationItem>
        <PaginationItem className="col-start-2 row-start-1 justify-self-end min-[22rem]:col-start-3">
          <PaginationNext
            className="text-sm"
            disabled={page >= lastPage}
            {...pageLink(Math.min(lastPage, page + 1), focusOnArrival)}
          />
        </PaginationItem>
      </PaginationContent>
    </Pagination>
  );
}
