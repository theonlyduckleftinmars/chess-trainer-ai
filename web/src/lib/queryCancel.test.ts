import { QueryClient } from "@tanstack/react-query";
import { beforeEach, expect, test, vi } from "vitest";
import { auth } from "@/auth/client";
import { watchSession } from "@/auth/session";
import { fakeServer } from "@/test/fakeServer";
import { session, storeSession } from "@/test/helpers";
import {
  accountsQuery,
  gameQuery,
  gamesQuery,
  goalsQuery,
  latestSyncQuery,
  repertoireQuery,
  weaknessesQuery,
} from "./endpoints";
import { botGameQuery, botGamesQuery } from "./botGames";

const gameId = "00000000-0000-4000-8000-000000000001";

const reads: [string, string, (client: QueryClient) => Promise<unknown>][] = [
  ["accounts", "/chess-accounts", (c) => c.fetchQuery(accountsQuery)],
  ["goals", "/goals", (c) => c.fetchQuery(goalsQuery)],
  ["latest sync", "/syncs/latest", (c) => c.fetchQuery(latestSyncQuery)],
  ["games", "/games", (c) => c.fetchInfiniteQuery(gamesQuery())],
  [
    "a filtered game list",
    "/games",
    (c) => c.fetchInfiniteQuery(gamesQuery({ color: "white" })),
  ],
  ["the repertoire", "/repertoire", (c) => c.fetchQuery(repertoireQuery({}))],
  ["the weak spots", "/weaknesses", (c) => c.fetchQuery(weaknessesQuery({}))],
  ["a game", `/games/${gameId}`, (c) => c.fetchQuery(gameQuery(gameId))],
  ["the bot games", "/bot-games", (c) => c.fetchQuery(botGamesQuery)],
  [
    "a bot game",
    `/bot-games/${gameId}`,
    (c) => c.fetchQuery(botGameQuery(gameId)),
  ],
];

beforeEach(async () => {
  storeSession(session);
  vi.mocked(auth.getSession).mockResolvedValue({
    data: { session },
    error: null,
  } as never);
  vi.mocked(auth.onAuthStateChange).mockImplementation((callback) => {
    void callback("INITIAL_SESSION", session);
    return { data: { subscription: { unsubscribe: vi.fn() } } } as never;
  });
  await watchSession(new QueryClient());
});

test.each(reads)(
  "the read of %s is aborted with its query",
  async (_, path, start) => {
    const server = fakeServer({ [`GET ${path}`]: () => new Promise(() => {}) });
    const client = new QueryClient();
    const reading = start(client).catch(() => undefined);
    await vi.waitFor(() => expect(server.count(`GET ${path}`)).toBe(1));

    await client.cancelQueries();

    await reading;
    const [, init] = vi.mocked(fetch).mock.calls[0];
    expect(init?.signal?.aborted).toBe(true);
  },
);
