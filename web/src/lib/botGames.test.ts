import { expect, test } from "vitest";
import { aBotGame, aBotGameWithMoves } from "@/test/botGamesServer";
import {
  botGameDetailSchema,
  botGameSchema,
  startBotGameSchema,
} from "./botGames";

const parses =
  (schema: { safeParse: (v: unknown) => { success: boolean } }) =>
  (value: unknown) =>
    schema.safeParse(value).success;
const summary = parses(botGameSchema);
const detail = parses(botGameDetailSchema);
const start = parses(startBotGameSchema);

test("a finished game, a waiting game and a failed game parse", () => {
  expect(summary(aBotGame())).toBe(true);
  expect(
    summary(aBotGame({ status: "queued", result: null, ending: null })),
  ).toBe(true);
  expect(
    summary(
      aBotGame({
        status: "failed",
        error_code: "bot_game_timed_out",
        result: null,
        ending: null,
      }),
    ),
  ).toBe(true);
  expect(summary(aBotGame({ your_source: "shadow" }))).toBe(true);
});

test("the detail adds the moves, which are null until the game is done", () => {
  expect(detail(aBotGameWithMoves())).toBe(true);
  expect(detail({ ...aBotGame(), moves: null })).toBe(true);
  expect(detail(aBotGame())).toBe(false);
  expect(detail({ ...aBotGame(), moves: "e2e4" })).toBe(false);
});

const base = aBotGame();

test.each([
  ["an ID that is not a UUID", { ...base, id: "42" }],
  ["a site we don't know", { ...base, site: "chess24" }],
  ["a time control we don't know", { ...base, time_class: "hyper" }],
  ["a colour that is not white or black", { ...base, your_color: "red" }],
  ["a source we don't know", { ...base, your_source: "guess" }],
  ["a fractional rating", { ...base, your_rating: 850.5 }],
  ["a missing goal rating", { ...base, goal_rating: undefined }],
  ["a same_group that is not a boolean", { ...base, same_group: "yes" }],
  ["a status we don't know", { ...base, status: "paused" }],
  ["a result that is not a colour or a draw", { ...base, result: "win" }],
  ["an ending we don't know", { ...base, ending: "resigned" }],
  ["a time that is not a time", { ...base, created_at: "yesterday" }],
  ["an error code that is missing", { ...base, error_code: undefined }],
])("an answer with %s is refused", (_, value) => {
  expect(summary(value)).toBe(false);
});

test("the result can be a draw and the ending any of the six", () => {
  for (const ending of [
    "checkmate",
    "stalemate",
    "repetition",
    "fifty_moves",
    "insufficient_material",
    "move_cap",
  ]) {
    expect(summary(aBotGame({ result: "draw", ending }))).toBe(true);
  }
});

test("a request needs a site, a time control and a colour, and nothing else is checked", () => {
  const body = { site: "lichess", time_class: "blitz", your_color: "black" };
  expect(start(body)).toBe(true);
  expect(start({ ...body, site: "chess24" })).toBe(false);
  expect(start({ ...body, time_class: undefined })).toBe(false);
  expect(start({ ...body, your_color: "red" })).toBe(false);
});
