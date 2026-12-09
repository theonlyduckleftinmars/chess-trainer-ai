import type { Site } from "@/lib/vocab";

const CHESSCOM_ID = /^(live|daily)-([0-9]{1,20})$/;
const LICHESS_ID = /^[A-Za-z0-9]{8}$/;

export function originalGameUrl(site: Site, externalId: string) {
  if (site === "chesscom") {
    const found = CHESSCOM_ID.exec(externalId);
    return found && `https://www.chess.com/game/${found[1]}/${found[2]}`;
  }
  return LICHESS_ID.test(externalId)
    ? `https://lichess.org/${externalId}`
    : null;
}
