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

function changeOne(sql: string, name: string, value: string, what: string) {
  const changed = execFileSync(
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
