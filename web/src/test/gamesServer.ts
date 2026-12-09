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

export type Handlers = Parameters<typeof fakeServer>[0];

export function gamesBackend(overrides: Handlers = {}) {
  return fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([aGoal()]),
    "GET /syncs/latest": () => reply(null),
    "GET /games": () => page([]),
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
      const cursor = call.url.searchParams.get("cursor");
      const left = [...rows]
        .sort(newestFirst)
        .filter(
          (row) => cursor === null || `${row.played_at}_${row.id}` < cursor,
        );
      const shown = left.slice(0, size);
      const last = shown[shown.length - 1];
      return page(
        shown,
        left.length > size ? `${last.played_at}_${last.id}` : null,
      );
    },
  };
}

export function shownIds() {
  return within(screen.getByRole("region", { name: "Games" }))
    .getAllByRole("link")
    .map((link) => link.getAttribute("href")?.replace("/games/", ""));
}
