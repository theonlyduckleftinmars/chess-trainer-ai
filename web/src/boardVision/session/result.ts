import {
  dueItems,
  STATES,
  STEPS,
  stepDone,
  stepOf,
  type MasteryState,
  type Progress,
  type Prompt,
  type SessionId,
} from "../mastery";
import { isMixed, type SquareSessionId } from "./queues";

export const RESULT_KEY = ["board-vision", "last-session"] as const;

export type MovedUp = {
  readonly mastered: readonly string[];
  readonly known: readonly string[];
  readonly learning: readonly string[];
};

export type SessionResult = {
  readonly session: SquareSessionId | "play";
  readonly early: boolean;
  readonly right: number;
  readonly answered: number;
  readonly title: string;
  readonly up: MovedUp;
  readonly review: readonly string[];
  readonly nextLine: string;
  readonly why: string;
};

type Tally = {
  readonly session: SquareSessionId;
  readonly early: boolean;
  readonly right: number;
  readonly answered: number;
  readonly touched: readonly Prompt[];
  readonly missed: readonly Prompt[];
  readonly start: Progress;
  readonly final: Progress;
  readonly today: number;
};

const SECOND_DAY =
  "Mastery needs a second day. A square you got to known today can be mastered tomorrow at the earliest.";
const FORGOTTEN =
  "Forgotten squares go back into their step until they are mastered again.";

const rank = (state: MasteryState) => STATES.indexOf(state);
const stateIn = (progress: Progress, { step, item }: Prompt) =>
  progress.steps[step][item]?.state ?? "new";

export function plural(count: number, one: string, many: string) {
  return `${count} ${count === 1 ? one : many}`;
}

export function headingOf(session: SessionId) {
  if (session === "check") return "2-minute check";
  if (session === "mix") return "Practice";
  return stepOf(session).title;
}

export function titleOf(session: SquareSessionId) {
  if (session === "check") return "2-minute check";
  if (session === "mix") return "Practice";
  const step = stepOf(session);
  return `${step.title}, ${step.sub}`;
}

function labelOf(prompt: Prompt, mixed: boolean) {
  if (!mixed) return prompt.item;
  const step = stepOf(prompt.step);
  const mode = step.mode === "find" ? "Find" : "Name";
  return `${prompt.item} (${mode}, ${step.sub})`;
}

function movedUp({ touched, start, final, session }: Tally): MovedUp {
  const mixed = isMixed(session);
  const groups: Record<"mastered" | "known" | "learning", string[]> = {
    mastered: [],
    known: [],
    learning: [],
  };
  for (const prompt of touched) {
    const to = stateIn(final, prompt);
    if (to !== "new" && rank(to) > rank(stateIn(start, prompt))) {
      groups[to].push(labelOf(prompt, mixed));
    }
  }
  return groups;
}

function whatNext(tally: Tally): { nextLine: string; why: string } {
  const { session, missed, final, today } = tally;
  if (isMixed(session)) {
    return {
      nextLine: missed.length
        ? `${plural(missed.length, "square goes", "squares go")} back into practice, starting tomorrow.`
        : "Everything is still mastered. Next check in about 3 weeks.",
      why: FORGOTTEN,
    };
  }
  if (stepDone(final, session)) {
    const upcoming = STEPS[STEPS.findIndex((step) => step.id === session) + 1];
    return {
      nextLine: upcoming
        ? `Step mastered. Next: ${upcoming.title}, ${upcoming.id === "play" ? "openings" : upcoming.sub}.`
        : "Board vision mastered.",
      why: "",
    };
  }
  const tomorrow = new Set([
    ...dueItems(final, session, today + 1),
    ...missed.map((prompt) => prompt.item),
  ]);
  return {
    nextLine: `Tomorrow, ${plural(tomorrow.size, "square", "squares")} due.`,
    why: SECOND_DAY,
  };
}

export function buildResult(tally: Tally): SessionResult {
  const mixed = isMixed(tally.session);
  return {
    session: tally.session,
    early: tally.early,
    right: tally.right,
    answered: tally.answered,
    title: titleOf(tally.session),
    up: movedUp(tally),
    review: tally.missed.map((prompt) => labelOf(prompt, mixed)),
    ...whatNext(tally),
  };
}
