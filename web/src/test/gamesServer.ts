import { screen, waitFor, within } from "@testing-library/react";
import {
  aGoal,
  chesscomAccount,
  fakeServer,
  page,
  reply,
  type Call,
  type FakeGame,
} from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";

export const noPuzzles = {
  puzzles: [],
  due: 0,
  new: 0,
  next_due_at: null,
  games: 0,
};

export type Handlers = Parameters<typeof fakeServer>[0];

export function gamesBackend(overrides: Handlers = {}) {
  return fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([aGoal()]),
    "GET /syncs/latest": () => reply(null),
    "GET /games": () => page([]),
    "GET /puzzles": () => reply(noPuzzles),
    ...overrides,
  });
}

export async function openGames(path = "/games") {
  const router = await renderAt(path, session);
  await waitFor(() => {
    const loading = screen.queryAllByText(/^Loading/);
    if (loading.length > 0) throw new Error("still loading");
  });
  return router;
}

type Row = FakeGame;

const newestFirst = (a: Row, b: Row) =>
  `${b.played_at}_${b.id}`.localeCompare(`${a.played_at}_${a.id}`);

export function gameDatabase(initial: Row[], size: number) {
  const rows = [...initial];
  return {
    add: (row: Row) => rows.push(row),
    ids: () => [...rows].sort(newestFirst).map((row) => row.id),
    handler: (call: Call) => {
      const asked = Number(call.url.searchParams.get("page"));
      const shown = [...rows]
        .sort(newestFirst)
        .slice((asked - 1) * size, asked * size);
      return page(shown, {
        limit: size,
        page: asked,
        total: rows.length,
        reviewing: rows.filter((row) =>
          ["queued", "running"].includes(row.analysis_status),
        ).length,
      });
    },
  };
}

export function shownIds() {
  return within(screen.getByRole("region", { name: "Games" }))
    .getAllByRole("link")
    .map((link) => link.getAttribute("href") ?? "")
    .filter((href) => href.startsWith("/games/"))
    .map((href) => href.replace("/games/", ""));
}
