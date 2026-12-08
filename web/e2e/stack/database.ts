import { execFileSync } from "node:child_process";

const BACKDATE_SIGN_UP_EMAIL = `
  update auth.users
  set confirmation_sent_at = now() - interval '5 minutes'
  where email = :'address'
  returning 1;
`;

export function backdateSignUpEmail(address: string) {
  const changed = execFileSync(
    "psql",
    [
      process.env.DB_URL ?? "",
      "--no-psqlrc",
      "--quiet",
      "--tuples-only",
      "--no-align",
      "--set=ON_ERROR_STOP=1",
      `--set=address=${address}`,
      "--file=-",
    ],
    { encoding: "utf8", input: BACKDATE_SIGN_UP_EMAIL },
  );
  if (changed.trim() !== "1") {
    throw new Error(`Expected one user for ${address}, changed: ${changed}`);
  }
}
