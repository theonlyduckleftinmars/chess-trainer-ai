import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import {
  gamesKey,
  gamesQuery,
  isReviewing,
  type GamesData,
} from "@/lib/endpoints";
import type { GameFilter } from "@/lib/gameFilter";

export function useGameList(resets: number, filter: GameFilter) {
  const queryClient = useQueryClient();
  const list = useInfiniteQuery(gamesQuery(filter));
  const [focusPage, setFocusPage] = useState<number>();
  const pages = list.data?.pages ?? [];

  useEffect(() => {
    if (resets === 0) return;
    setFocusPage(undefined);
    queryClient.setQueriesData<GamesData>(
      { queryKey: gamesKey },
      (data) =>
        data && {
          pages: data.pages.slice(0, 1),
          pageParams: data.pageParams.slice(0, 1),
        },
    );
    void queryClient.invalidateQueries({ queryKey: gamesKey });
  }, [resets, queryClient]);

  useEffect(() => {
    if (focusPage !== undefined && pages.length > focusPage) {
      setFocusPage(undefined);
    }
  }, [focusPage, pages.length]);

  const rows = pages.flatMap((page, index) =>
    page.games.map((game, position) => ({
      game,
      autoFocus: index === focusPage && position === 0,
    })),
  );
  const nextPageFailed = list.isFetchNextPageError;

  return {
    rows,
    pending: list.isPending,
    loaded: list.data !== undefined,
    failure: list.isError
      ? {
          error: list.error,
          retry: () =>
            void (nextPageFailed ? list.fetchNextPage() : list.refetch()),
        }
      : undefined,
    reviewing: rows.filter((row) => isReviewing(row.game)).length,
    loadingMore: list.isFetchingNextPage,
    hasMore: list.hasNextPage && !nextPageFailed,
    showMore: () => {
      setFocusPage(pages.length);
      void list.fetchNextPage();
    },
  };
}

export type GameList = ReturnType<typeof useGameList>;
