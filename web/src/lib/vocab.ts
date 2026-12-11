export const sites = ["chesscom", "lichess"] as const;
export const timeClasses = [
  "bullet",
  "blitz",
  "rapid",
  "classical",
  "correspondence",
] as const;

export const colors = ["white", "black"] as const;

export const severities = ["inaccuracy", "mistake", "blunder"] as const;

export const phases = ["opening", "middlegame", "endgame"] as const;

export const mistakeTypes = [
  "missed_mate",
  "allowed_mate",
  "left_piece",
  "missed_piece",
  "left_pawn",
  "missed_pawn",
  "stalemate",
  "other",
] as const;

export const reviewWords = {
  queued: "Waiting for review",
  running: "Reviewing…",
} as const;

export const namedLinesMeaning =
  "Named lines are the opening moves that have a name in Lichess's list of openings.";

export type Color = (typeof colors)[number];
export type Site = (typeof sites)[number];
export type TimeClass = (typeof timeClasses)[number];
export type Severity = (typeof severities)[number];
export type Phase = (typeof phases)[number];
export type MistakeType = (typeof mistakeTypes)[number];

export const colorNames: Record<Color, string> = {
  white: "White",
  black: "Black",
};

export const siteNames: Record<Site, string> = {
  chesscom: "chess.com",
  lichess: "Lichess",
};

const timeClassNames: Record<TimeClass, string> = {
  bullet: "Bullet",
  blitz: "Blitz",
  rapid: "Rapid",
  classical: "Classical",
  correspondence: "Correspondence",
};

export function timeClassLabel(site: Site | undefined, timeClass: TimeClass) {
  return site === "chesscom" && timeClass === "correspondence"
    ? "Daily"
    : timeClassNames[timeClass];
}

export const MIN_RATING = 100;
export const MAX_RATING = 3500;
