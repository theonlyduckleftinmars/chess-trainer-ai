import { execFileSync } from "node:child_process";

const BACKDATE_SIGN_UP_EMAIL = `
  update auth.users
  set confirmation_sent_at = now() - interval '5 minutes'
  where email = :'address'
  returning 1;
`;

const FORGET_HUMAN_MOVES = `
  update public.analyses
  set human_moves = null
  where game_id = :'game'
  returning 1;
`;

const REVIEWED_GAME_EVALS = JSON.stringify([
  { cp: 28, best: "e2e4" },
  { cp: -71, best: "e7e5" },
  { cp: -68, best: "b1c3" },
  { mate: -1, best: "d8h4" },
  { end: "checkmate" },
]);

const ADD_REVIEWED_GAME = `
  with seeded as (
    insert into public.games (
      user_id, site, external_id, played_at, time_class, user_color, result,
      user_rating, opponent_rating, moves, analysis_status
    )
    values (
      :'user', 'chesscom', 'puzzle-0', now(), 'blitz', 'white', 'win',
      1000, 1000, 'f2f3 e7e5 g2g4 d8h4', 'done'
    )
    returning id
  )
  insert into public.analyses (
    game_id, user_id, engine, node_limit, evals, human_moves
  )
  select id, :'user'::uuid, 'Stockfish 19', 250000,
    '${REVIEWED_GAME_EVALS}'::jsonb, '[]'::jsonb
  from seeded
  returning 1;
`;

const BEST_MOVE_AT_THIRD_PLY = `
  select evals -> 2 ->> 'best'
  from public.analyses
  where user_id = :'user';
`;

const UCI_MOVE = /^[a-h][1-8][a-h][1-8][qrbn]?$/;

function psql(sql: string, name: string, value: string) {
  return execFileSync(
    "psql",
    [
      process.env.DB_URL ?? "",
      "--no-psqlrc",
      "--quiet",
      "--tuples-only",
      "--no-align",
      "--set=ON_ERROR_STOP=1",
      `--set=${name}=${value}`,
      "--file=-",
    ],
    { encoding: "utf8", input: sql },
  );
}

function changeOne(sql: string, name: string, value: string, what: string) {
  const changed = psql(sql, name, value);
  if (changed.trim() !== "1") {
    throw new Error(`Expected one ${what} for ${value}, changed: ${changed}`);
  }
}

export function backdateSignUpEmail(address: string) {
  changeOne(BACKDATE_SIGN_UP_EMAIL, "address", address, "user");
}

export function forgetHumanMoves(gameId: string) {
  changeOne(FORGET_HUMAN_MOVES, "game", gameId, "analysis");
}

export function addReviewedGame(userId: string) {
  changeOne(ADD_REVIEWED_GAME, "user", userId, "analysis");
}

export function bestMoveAtThePuzzle(userId: string) {
  const best = psql(BEST_MOVE_AT_THIRD_PLY, "user", userId).trim();
  if (!UCI_MOVE.test(best)) {
    throw new Error(`No stored best move for ${userId}: ${best}`);
  }
  return best;
}
