import {
  MAX_HINTS,
  MAX_WRONG_TRIES,
  type Checked,
  type PuzzleAnswer,
} from "@/lib/puzzles";

export type Session = {
  hints: number;
  wrongTries: number;
  tries: number;
  last: Checked | null;
  tried: string | null;
  ended: PuzzleAnswer | null;
};

export type Event =
  | { type: "hint" }
  | { type: "checked"; checked: Checked; move?: string | null };

export const START: Session = {
  hints: 0,
  wrongTries: 0,
  tries: 0,
  last: null,
  tried: null,
  ended: null,
};

export function reduce(session: Session, event: Event): Session {
  if (session.ended) return session;
  if (event.type === "hint") {
    return { ...session, hints: Math.min(session.hints + 1, MAX_HINTS) };
  }
  const { checked, move = null } = event;
  const next = {
    ...session,
    tries: session.tries + 1,
    last: checked,
    tried: move,
  };
  switch (checked.result) {
    case "solved":
    case "revealed":
      return { ...next, ended: checked.answer };
    case "game_move":
    case "not_good":
      return {
        ...next,
        wrongTries: Math.min(session.wrongTries + 1, MAX_WRONG_TRIES),
      };
    case "not_checked":
      return next;
  }
}
