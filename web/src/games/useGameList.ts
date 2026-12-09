import { useQueries, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { gamesPageQuery, isReviewing } from "@/lib/endpoints";

export function useGameList(resets: number) {
  const queryClient = useQueryClient();
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const [focusPage, setFocusPage] = useState<number>();
  const pages = useQueries({ queries: cursors.map(gamesPageQuery) });

  useEffect(() => {
    if (resets === 0) return;
    setCursors([null]);
    setFocusPage(undefined);
    void queryClient.invalidateQueries({
      queryKey: gamesPageQuery(null).queryKey,
    });
  }, [resets, queryClient]);

  const rows = pages.flatMap((page, index) =>
    (page.data?.games ?? []).map((game, position) => ({
      game,
      cursor: cursors[index],
      autoFocus: index === focusPage && position === 0,
    })),
  );
  const last = pages[pages.length - 1];
  const next = last.data?.next ?? null;

  return {
    rows,
    pending: pages[0].isPending,
    failed: pages.find((page) => page.isError),
    reviewing: rows.filter((row) => isReviewing(row.game)).length,
    loadingMore: cursors.length > 1 && last.isPending,
    hasMore: next !== null,
    showMore: () => {
      if (next === null) return;
      setFocusPage(cursors.length);
      setCursors([...cursors, next]);
    },
  };
}

export type GameList = ReturnType<typeof useGameList>;
