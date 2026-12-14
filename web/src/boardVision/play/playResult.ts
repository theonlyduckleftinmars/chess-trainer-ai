import {
  dueItems,
  kindOf,
  STATES,
  stepDone,
  type KindId,
  type MasteryState,
  type Progress,
} from "../mastery";
import { plural, type MovedUp, type SessionResult } from "../session/result";
import { kindLabel } from "./playFeedback";

export type PlayTally = {
  readonly early: boolean;
  readonly right: number;
  readonly answered: number;
  readonly touched: readonly KindId[];
  readonly missed: readonly string[];
  readonly start: Progress;
  readonly final: Progress;
  readonly today: number;
};

const SECOND_DAY =
  "Mastery needs a second day. A kind of move you got to known today can be mastered tomorrow at the earliest.";

const rank = (state: MasteryState) => STATES.indexOf(state);
const stateOf = (progress: Progress, kind: KindId) =>
  progress.steps.play[kind]?.state ?? "new";

function movedUp({ touched, start, final }: PlayTally): MovedUp {
  const groups: Record<"mastered" | "known" | "learning", string[]> = {
    mastered: [],
    known: [],
    learning: [],
  };
  for (const kind of touched) {
    const to = stateOf(final, kind);
    if (to !== "new" && rank(to) > rank(stateOf(start, kind))) {
      groups[to].push(kindLabel(kind));
    }
  }
  return groups;
}

function whatNext({ missed, final, today }: PlayTally) {
  if (stepDone(final, "play")) {
    return { nextLine: "Board vision mastered.", why: "" };
  }
  const tomorrow = new Set<string>([
    ...dueItems(final, "play", today + 1),
    ...missed.map(kindOf),
  ]);
  return {
    nextLine: `Tomorrow, ${plural(tomorrow.size, "kind", "kinds")} due.`,
    why: SECOND_DAY,
  };
}

export function buildPlayResult(tally: PlayTally): SessionResult {
  return {
    session: "play",
    early: tally.early,
    right: tally.right,
    answered: tally.answered,
    title: "Play the move, openings",
    up: movedUp(tally),
    review: tally.missed,
    ...whatNext(tally),
  };
}
