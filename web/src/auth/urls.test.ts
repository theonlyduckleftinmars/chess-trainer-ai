import { expect, test } from "vitest";
import { safeReturnAddress } from "./urls";

const routes = [
  "/",
  "/sign-in",
  "/games",
  "/games/$gameId",
  "/repertoire",
  "/puzzles",
  "/bot-games",
  "/bot-games/$botGameId",
  "/auth/callback",
  "/settings",
  "/settings/lichess",
];
const id = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d";

test.each([
  "//evil.example",
  "/\\evil.example",
  "/games\\evil",
  "https://evil.example",
  "https://evil.example/games",
  "/\t/evil.example",
  "/\t/[",
  "/\n/[",
  "/%2Fevil.example",
  "/%5Cevil.example",
  "/games/../evil",
  "/nowhere",
  "/auth/callback",
  "/auth/callback#type=recovery&token_hash=placeholder",
  "/auth/./callback",
  "/auth/callback?next=/games",
  "/settings/lichess",
  "/settings/lichess?code=liu_abc&state=abc",
  "games",
  "",
  "/games/",
  "/repertoire/",
  "/repertoire/extra",
  "/repertoire\\evil",
  "//repertoire?site=chesscom",
  "/games/$gameId",
  "/games/abc",
  "/games/not-an-id",
  `/games/${id.toUpperCase()}`,
  `/games/${id}/`,
  `/games/${id}/extra`,
  `/games/${id}x`,
  `/games/x${id}`,
  `/games/${id.slice(1)}`,
  `/games//${id}`,
  `//games/${id}`,
  `/games/${id}\\evil`,
  `/games/%30a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d`,
  `/games/${id}%2F..%2F..`,
  `/games/${id}/../../evil`,
  `/games/./../evil`,
  `/gamesx/${id}`,
  "/bot-games/$botGameId",
  "/bot-games/abc",
  "/bot-games/not-an-id",
  `/bot-games/${id.toUpperCase()}`,
  `/bot-games/${id}/`,
  `/bot-games/${id}/extra`,
  `/bot-games/${id}x`,
  `/bot-games/x${id}`,
  `/bot-games/${id.slice(1)}`,
  `/bot-games//${id}`,
  `//bot-games/${id}`,
  `/bot-games\\${id}`,
  `/bot-games/${id}\\evil`,
  `/bot-games/%30a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d`,
  `/bot-games/${id}%2F..%2F..`,
  `/bot-games/${id}/../../evil`,
  `/bot-games/../evil`,
  `/bot-gamesx/${id}`,
  `/bot-games-/${id}`,
  `https://evil.example/bot-games/${id}`,
  `/\t/evil.example/bot-games/${id}`,
  `/auth/callback/${id}`,
  `/settings/${id}`,
  `https://evil.example/games/${id}`,
  `/\t/evil.example/games/${id}`,
])("drops the return address %j", (value) => {
  expect(safeReturnAddress(value, routes)).toBeUndefined();
});

test("keeps Settings but never the Lichess return page with a pair in it", () => {
  expect(safeReturnAddress("/settings", routes)).toBe("/settings");
});

test("keeps a single-slash address that matches a route", () => {
  expect(safeReturnAddress("/games", routes)).toBe("/games");
  expect(safeReturnAddress("/games?page=2#top", routes)).toBe(
    "/games?page=2#top",
  );
});

test("keeps a filtered game list and a filtered repertoire, filters and all", () => {
  const games = "/games?opening=Sicilian%20Defense&color=white&site=chesscom";
  const repertoire = "/repertoire?site=lichess&time_class=blitz";
  expect(safeReturnAddress(games, routes)).toBe(games);
  expect(safeReturnAddress(repertoire, routes)).toBe(repertoire);
});

test("keeps the puzzle page and its filters, and a numbered page of games", () => {
  const puzzles = "/puzzles?type=left_piece&phase=endgame";
  expect(safeReturnAddress("/puzzles", routes)).toBe("/puzzles");
  expect(safeReturnAddress(puzzles, routes)).toBe(puzzles);
  expect(safeReturnAddress("/games?page=3", routes)).toBe("/games?page=3");
  expect(safeReturnAddress("/games?page=3&site=lichess", routes)).toBe(
    "/games?page=3&site=lichess",
  );
});

test.each([
  "/puzzles/",
  "/puzzles/extra",
  "//puzzles?type=other",
  "/puzzles\\evil",
  "/puzzlesx",
  "/%2Fpuzzles",
  "https://evil.example/puzzles",
])("drops the puzzle return address %j", (value) => {
  expect(safeReturnAddress(value, routes)).toBeUndefined();
});

test("keeps a game address with a real ID, and what follows it like any other", () => {
  expect(safeReturnAddress(`/games/${id}`, routes)).toBe(`/games/${id}`);
  expect(safeReturnAddress(`/games/${id}?move=3#top`, routes)).toBe(
    `/games/${id}?move=3#top`,
  );
});

test("keeps a bot game address with a real ID, and what follows it like any other", () => {
  expect(safeReturnAddress("/bot-games", routes)).toBe("/bot-games");
  expect(safeReturnAddress(`/bot-games/${id}`, routes)).toBe(
    `/bot-games/${id}`,
  );
  expect(safeReturnAddress(`/bot-games/${id}?move=3#top`, routes)).toBe(
    `/bot-games/${id}?move=3#top`,
  );
});

test("accepts a bot game address whatever the list of routes says", () => {
  expect(safeReturnAddress(`/bot-games/${id}`, [])).toBe(`/bot-games/${id}`);
});

test("accepts a game address whatever the list of routes says", () => {
  expect(safeReturnAddress(`/games/${id}`, [])).toBe(`/games/${id}`);
});

test("drops a missing return address", () => {
  expect(safeReturnAddress(undefined, routes)).toBeUndefined();
});
