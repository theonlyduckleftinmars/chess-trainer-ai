import { hashKey, queryOptions } from "@tanstack/react-query";
import { z } from "zod";
import { request, requestPage } from "./api";
import {
  withParams,
  type GameFilter,
  type RepertoireFilter,
} from "./gameFilter";
import { polling } from "./polling";
import {
  colors,
  mistakeTypes,
  phases,
  severities,
  sites,
  timeClasses,
  type Site,
  type TimeClass,
} from "./vocab";

const timestamp = z.iso.datetime({ offset: true });

const accountSchema = z.object({
  site: z.enum(sites),
  username: z.string(),
  last_synced_at: timestamp.nullable(),
  auto_sync_until: timestamp.nullable().default(null),
  verified_at: timestamp.nullable().default(null),
});

const LICHESS_AUTHORIZE = "https://lichess.org/oauth?";

const authorizeSchema = z.object({
  authorize_url: z.string().startsWith(LICHESS_AUTHORIZE),
});

const goalSchema = z.object({
  site: z.enum(sites),
  time_class: z.enum(timeClasses),
  current_rating: z.number().int(),
  goal_rating: z.number().int(),
});

export const syncedGoalSchema = goalSchema.extend({
  rating_synced_at: timestamp.nullable().optional(),
});

const syncSchema = z.object({
  id: z.uuid(),
  site: z.enum(sites),
  status: z.enum(["queued", "running", "done", "failed"]),
  imported_count: z.number().int(),
  skipped_count: z.number().int(),
  error_code: z.string().nullable(),
});

const openingSchema = z.object({ eco: z.string(), name: z.string() });

const gameSchema = z.object({
  id: z.uuid(),
  site: z.enum(sites),
  external_id: z.string(),
  played_at: timestamp,
  time_class: z.enum(timeClasses),
  user_color: z.enum(colors),
  result: z.enum(["win", "loss", "draw"]),
  user_rating: z.number().int(),
  opponent_rating: z.number().int(),
  analysis_status: z.enum(["none", "queued", "running", "done", "failed"]),
  analysis_error: z.string().nullable(),
  opening: openingSchema.nullable(),
  counts: z
    .object({
      inaccuracy: z.number().int(),
      mistake: z.number().int(),
      blunder: z.number().int(),
    })
    .nullable(),
});

export const humanMoveSchema = z.object({
  san: z.string(),
  uci: z.string(),
  pct: z.number().int().min(0).max(100),
});

const flaggedMoveSchema = z.object({
  half_move: z.number().int().positive(),
  move: z.string(),
  best_move: z.string().nullable(),
  severity: z.enum(severities),
  chance_before: z.number(),
  chance_after: z.number(),
  explanation: z.string(),
  llm_explanation: z.string().nullable(),
  human_moves: z.array(humanMoveSchema).nullable(),
});

const gameDetailSchema = gameSchema.extend({
  book_exit: z
    .object({
      ply: z.number().int().positive(),
      by: z.enum(["user", "opponent"]).nullable(),
    })
    .nullable(),
  moves: z.array(z.string()),
  goal: goalSchema.nullable(),
  win_chances: z.array(z.number()),
  flagged: z.array(flaggedMoveSchema),
  review_outdated: z.boolean(),
  human_rating: z.number().int().nullable(),
  llm_available: z.boolean(),
});

export const explanationSchema = z.object({
  half_move: z.number().int().positive(),
  text: z.string(),
  source: z.enum(["llm", "template"]),
  reason: z.string().nullable(),
});

const queuedReviewSchema = z.object({
  id: z.uuid(),
  analysis_status: z.literal("queued"),
});

const rate = z.number().min(0).max(1);
const count = z.number().int().nonnegative();

const repertoireRowSchema = z.object({
  opening: z.string(),
  games: z.number().int().positive(),
  wins: count,
  draws: count,
  losses: count,
  left_book_first: rate.nullable(),
  average_exit_ply: z.number().positive().nullable(),
});

const repertoireSchema = z.object({
  white: z.array(repertoireRowSchema),
  black: z.array(repertoireRowSchema),
  left_out: z.object({ white: count, black: count }),
  untagged_games: count,
});

const severityCounts = z.object({
  inaccuracy: count,
  mistake: count,
  blunder: count,
});

export const weaknessesSchema = z.object({
  games: count,
  phases: z.array(
    z.object({
      phase: z.enum(phases),
      your_moves: count,
      flagged: severityCounts,
    }),
  ),
  types: z.array(
    z.object({
      type: z.enum(mistakeTypes),
      flagged: severityCounts,
      also_at_goal: count,
      rare_at_goal: count,
      unknown_at_goal: count,
      examples: z
        .array(
          z.object({
            game_id: z.uuid(),
            half_move: z.number().int().positive(),
          }),
        )
        .max(3),
    }),
  ),
  goals: z.array(goalSchema),
});

const exportSchema = z.record(
  z.string(),
  z.array(z.record(z.string(), z.unknown())),
);

export type Account = z.infer<typeof accountSchema>;
export type Goal = z.infer<typeof goalSchema>;
export type SyncedGoal = z.infer<typeof syncedGoalSchema>;
export type Sync = z.infer<typeof syncSchema>;
export type Game = z.infer<typeof gameSchema>;
export type GameDetail = z.infer<typeof gameDetailSchema>;
export type FlaggedMove = z.infer<typeof flaggedMoveSchema>;
export type Explanation = z.infer<typeof explanationSchema>;
export type Repertoire = z.infer<typeof repertoireSchema>;
export type RepertoireRow = z.infer<typeof repertoireRowSchema>;
export type Weaknesses = z.infer<typeof weaknessesSchema>;
export type GamesPage = {
  games: Game[];
  limit: number;
  page: number;
  total: number;
  reviewing: number;
};

const get = <T>(path: string, schema: z.ZodType<T>, signal: AbortSignal) =>
  request("GET", path, schema, undefined, undefined, signal);

export const accountsQuery = queryOptions({
  queryKey: ["chess-accounts"],
  queryFn: ({ signal }) =>
    get("/chess-accounts", z.array(accountSchema), signal),
});

export const goalsQuery = queryOptions({
  queryKey: ["goals"],
  queryFn: ({ signal }) => get("/goals", z.array(syncedGoalSchema), signal),
});

export function isRunning(sync: Sync | null | undefined) {
  return sync?.status === "queued" || sync?.status === "running";
}

export const latestSync = (owner?: string, signal?: AbortSignal) =>
  request(
    "GET",
    "/syncs/latest",
    syncSchema.nullable(),
    undefined,
    owner,
    signal,
  );

export const latestSyncQuery = queryOptions({
  queryKey: ["syncs", "latest"],
  queryFn: ({ signal }) => latestSync(undefined, signal),
  ...polling(isRunning),
});

export function isReviewing(game: Game) {
  return (
    game.analysis_status === "queued" || game.analysis_status === "running"
  );
}

export const gamesKey = ["games"] as const;
export const GAMES_PER_PAGE = 7;
export const STARTING_GOAL_GAMES = 20;

export const gamesQuery = (
  filter: GameFilter = {},
  page = 1,
  limit = GAMES_PER_PAGE,
) =>
  queryOptions({
    queryKey: [...gamesKey, filter, page, limit],
    queryFn: async ({ signal }): Promise<GamesPage> => {
      const { data, meta } = await requestPage(
        withParams("/games", {
          ...filter,
          page: String(page),
          limit: String(limit),
        }),
        z.array(gameSchema),
        undefined,
        signal,
      );
      return { games: data, ...meta };
    },
    placeholderData: (previous, previousQuery) =>
      previous?.games.length &&
      previousQuery &&
      hashKey(previousQuery.queryKey.slice(0, 2)) ===
        hashKey([...gamesKey, filter])
        ? previous
        : undefined,
    ...polling((data: GamesPage | undefined) => (data?.reviewing ?? 0) > 0),
  });

export const gameQuery = (gameId: string) =>
  queryOptions({
    queryKey: ["game", gameId],
    queryFn: ({ signal }) => get(`/games/${gameId}`, gameDetailSchema, signal),
    ...polling((game: GameDetail | undefined) => !!game && isReviewing(game)),
    retry: (failures, error) => failures < 2 && error.code !== "not_found",
  });

export const repertoireQuery = (filter: RepertoireFilter) =>
  queryOptions({
    queryKey: ["repertoire", filter],
    queryFn: ({ signal }) =>
      get(withParams("/repertoire", filter), repertoireSchema, signal),
  });

export const weaknessesQuery = (filter: RepertoireFilter) =>
  queryOptions({
    queryKey: ["weaknesses", filter],
    queryFn: ({ signal }) =>
      get(withParams("/weaknesses", filter), weaknessesSchema, signal),
    refetchOnWindowFocus: false,
  });

export const startReview = (gameId: string, owner: string) =>
  request(
    "POST",
    `/games/${gameId}/analysis`,
    queuedReviewSchema,
    undefined,
    owner,
  );

export const explainMove = (gameId: string, halfMove: number, owner: string) =>
  request(
    "POST",
    `/games/${gameId}/explanations`,
    explanationSchema,
    { half_move: halfMove },
    owner,
  );

export const linkAccount = (site: Site, username: string, owner: string) =>
  request("PUT", `/chess-accounts/${site}`, accountSchema, { username }, owner);

export const setAutoSync = (site: Site, on: boolean, owner: string) =>
  request(
    "PUT",
    `/chess-accounts/${site}/auto-sync`,
    accountSchema,
    { on },
    owner,
  );

export const startLichessVerify = (owner: string) =>
  request(
    "POST",
    "/chess-accounts/lichess/verify/start",
    authorizeSchema,
    undefined,
    owner,
  );

export const finishLichessVerify = (
  code: string,
  state: string,
  owner: string,
) =>
  request(
    "POST",
    "/chess-accounts/lichess/verify/finish",
    accountSchema,
    { code, state },
    owner,
  );

export const needsVerifying = (account: Account) =>
  account.site === "lichess" && account.verified_at === null;

export const unlinkAccount = (site: Site, owner: string) =>
  request("DELETE", `/chess-accounts/${site}`, z.null(), undefined, owner);

export const saveGoal = (goal: Goal, owner: string) =>
  request(
    "PUT",
    `/goals/${goal.site}/${goal.time_class}`,
    syncedGoalSchema,
    { current_rating: goal.current_rating, goal_rating: goal.goal_rating },
    owner,
  );

export const removeGoal = (site: Site, timeClass: TimeClass, owner: string) =>
  request("DELETE", `/goals/${site}/${timeClass}`, z.null(), undefined, owner);

export const startSync = (site: Site, owner: string) =>
  request("POST", "/syncs", syncSchema, { site }, owner);

export const exportData = (owner: string) =>
  request("GET", "/account/export", exportSchema, undefined, owner);

export const deleteAccount = (owner: string) =>
  request("DELETE", "/account", z.null(), undefined, owner);

const boardVisionItemSchema = z.object({
  skill: z.enum(["find", "name", "move"]),
  side: z.enum(["white", "black"]),
  item: z.string(),
  state: z.enum(["learning", "known", "mastered"]),
  run: z.number().int().min(0).max(3),
  run_days: z.number().int().min(0).max(3),
  last_day: z.iso.date().nullable(),
  due_on: z.iso.date(),
});

export const boardVisionSchema = z.object({
  items: z.array(boardVisionItemSchema),
  next_check_at: timestamp.nullable(),
});
export type SavedBoardVision = z.infer<typeof boardVisionSchema>;
export type BoardVisionAnswers = {
  answers: {
    skill: "find" | "name" | "move";
    side: "white" | "black";
    item: string;
    right: boolean;
    ms: number;
  }[];
  played_on: string;
};

export const getBoardVision = (signal: AbortSignal) =>
  get("/board-vision/progress", boardVisionSchema, signal);

export const saveBoardVisionAnswers = (
  body: BoardVisionAnswers,
  owner: string,
) => request("POST", "/board-vision/answers", boardVisionSchema, body, owner);
