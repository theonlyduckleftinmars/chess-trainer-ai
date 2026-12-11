import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { gamesKey, gamesQuery } from "@/lib/endpoints";
import type { GameFilter } from "@/lib/gameFilter";

export function useGameList(resets: number, filter: GameFilter, page: number) {
  const queryClient = useQueryClient();
  const list = useQuery(gamesQuery(filter, page));
  const [focusPage, setFocusPage] = useState<number>();
  const focusing =
    !list.isPlaceholderData &&
    list.data !== undefined &&
    list.data.page === focusPage;

  useEffect(() => {
    if (resets === 0) return;
    void queryClient.invalidateQueries({ queryKey: gamesKey });
  }, [resets, queryClient]);

  useEffect(() => {
    if (focusing) setFocusPage(undefined);
  }, [focusing]);

  const total = list.data?.total ?? 0;
  const pages = Math.ceil(total / (list.data?.limit ?? 1));

  return {
    rows: (list.data?.games ?? []).map((game, position) => ({
      game,
      autoFocus: focusing && position === 0,
    })),
    page,
    pages,
    lastPage: Math.max(pages, page),
    total,
    pending: list.isPending,
    loaded: list.data !== undefined,
    changing: list.isPlaceholderData,
    failure: list.isError
      ? { error: list.error, retry: () => void list.refetch() }
      : undefined,
    reviewing: list.data?.reviewing ?? 0,
    focusOnArrival: setFocusPage,
  };
}

export type GameList = ReturnType<typeof useGameList>;
