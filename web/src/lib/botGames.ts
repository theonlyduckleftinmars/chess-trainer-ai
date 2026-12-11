import { queryOptions } from "@tanstack/react-query";
import { z } from "zod";
import { request } from "./api";
import { polling } from "./polling";
import { colors, sites, timeClasses } from "./vocab";

export const BOT_GAMES_KEPT = 10;

export const botEndings = [
  "checkmate",
  "stalemate",
  "repetition",
  "fifty_moves",
  "insufficient_material",
  "move_cap",
] as const;

const timestamp = z.iso.datetime({ offset: true });

export const startBotGameSchema = z.object({
  site: z.enum(sites),
  time_class: z.enum(timeClasses),
  your_color: z.enum(colors),
});

export const botGameSchema = startBotGameSchema.extend({
  id: z.uuid(),
  your_source: z.enum(["rating", "shadow"]),
  your_rating: z.number().int(),
  goal_rating: z.number().int(),
  same_group: z.boolean(),
  status: z.enum(["queued", "running", "done", "failed"]),
  error_code: z.string().nullable(),
  result: z.enum([...colors, "draw"]).nullable(),
  ending: z.enum(botEndings).nullable(),
  created_at: timestamp,
  updated_at: timestamp,
});

export const botGameDetailSchema = botGameSchema.extend({
  moves: z.array(z.string()).nullable(),
});

export type StartBotGame = z.infer<typeof startBotGameSchema>;
export type BotGame = z.infer<typeof botGameSchema>;
export type BotGameDetail = z.infer<typeof botGameDetailSchema>;

export const isPlaying = (game: Pick<BotGame, "status"> | undefined) =>
  game?.status === "queued" || game?.status === "running";

const get = <T>(path: string, schema: z.ZodType<T>, signal: AbortSignal) =>
  request("GET", path, schema, undefined, undefined, signal);

export const botGamesQuery = queryOptions({
  queryKey: ["bot-games"],
  queryFn: ({ signal }) => get("/bot-games", z.array(botGameSchema), signal),
  ...polling((games: BotGame[] | undefined) => !!games?.some(isPlaying)),
});

export const botGameQuery = (botGameId: string) =>
  queryOptions({
    queryKey: ["bot-game", botGameId],
    queryFn: ({ signal }) =>
      get(`/bot-games/${botGameId}`, botGameDetailSchema, signal),
    ...polling(isPlaying),
    retry: (failures, error) => failures < 2 && error.code !== "not_found",
  });

export const startBotGame = (body: StartBotGame, owner: string) =>
  request("POST", "/bot-games", botGameSchema, body, owner);

export const deleteBotGame = (botGameId: string, owner: string) =>
  request("DELETE", `/bot-games/${botGameId}`, z.null(), undefined, owner);
