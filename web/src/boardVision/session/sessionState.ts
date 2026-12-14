import { requeue, stepOf, type Progress, type Prompt } from "../mastery";
import { INTRO, plain, type Feedback } from "./feedback";
import { isMixed, type SquareSessionId } from "./queues";

export type SessionState = {
  readonly session: SquareSessionId;
  readonly queue: readonly Prompt[];
  readonly index: number;
  readonly start: Progress;
  readonly latest: Progress;
  readonly right: number;
  readonly answered: number;
  readonly touched: readonly Prompt[];
  readonly missed: readonly Prompt[];
  readonly feedback: Feedback;
  readonly say: string;
  readonly miss: { readonly picked: string } | null;
  readonly blink: string | null;
  readonly typed: string;
};

export type SessionAction =
  | {
      type: "right";
      picked: string;
      progress: Progress;
      feedback: Feedback;
    }
  | {
      type: "missed";
      picked: string;
      progress: Progress;
      feedback: Feedback;
    }
  | { type: "advance" }
  | { type: "typed"; value: string }
  | { type: "unblink" };

export function promptOf(state: SessionState): Prompt | undefined {
  return state.queue[state.index];
}

export function isFinished(state: SessionState) {
  return state.index >= state.queue.length;
}

export function describe(prompt: Prompt, index: number, total: number) {
  return stepOf(prompt.step).mode === "find"
    ? `Find ${prompt.item}, ${index + 1} of ${total}.`
    : `Name the marked square, ${index + 1} of ${total}.`;
}

export function startSession(
  session: SquareSessionId,
  queue: readonly Prompt[],
  progress: Progress,
): SessionState {
  const first = queue[0];
  return {
    session,
    queue,
    index: 0,
    start: progress,
    latest: progress,
    right: 0,
    answered: 0,
    touched: [],
    missed: [],
    feedback: INTRO,
    say: first ? describe(first, 0, queue.length) : "",
    miss: null,
    blink: null,
    typed: "",
  };
}

const same = (a: Prompt, b: Prompt) => a.step === b.step && a.item === b.item;
const withUnique = (list: readonly Prompt[], prompt: Prompt) =>
  list.some((other) => same(other, prompt)) ? list : [...list, prompt];

function sayNext(
  queue: readonly Prompt[],
  next: number,
  feedback: Feedback,
): string {
  const prompt = queue[next];
  return prompt
    ? `${plain(feedback)} ${describe(prompt, next, queue.length)}`
    : plain(feedback);
}

export function sessionReducer(
  state: SessionState,
  action: SessionAction,
): SessionState {
  const prompt = promptOf(state);
  switch (action.type) {
    case "right": {
      if (!prompt) return state;
      const next = state.index + 1;
      return {
        ...state,
        index: next,
        latest: action.progress,
        right: state.right + 1,
        answered: state.answered + 1,
        touched: withUnique(state.touched, prompt),
        feedback: action.feedback,
        say: sayNext(state.queue, next, action.feedback),
        blink: stepOf(prompt.step).mode === "find" ? action.picked : null,
        typed: "",
      };
    }
    case "missed": {
      if (!prompt) return state;
      return {
        ...state,
        queue: isMixed(state.session)
          ? state.queue
          : requeue(state.queue, state.index, prompt),
        latest: action.progress,
        answered: state.answered + 1,
        touched: withUnique(state.touched, prompt),
        missed: withUnique(state.missed, prompt),
        feedback: action.feedback,
        miss: { picked: action.picked },
        blink: null,
      };
    }
    case "advance": {
      const next = state.index + 1;
      return {
        ...state,
        index: next,
        miss: null,
        typed: "",
        say: sayNext(state.queue, next, state.feedback),
      };
    }
    case "typed":
      return state.miss ? state : { ...state, typed: action.value };
    case "unblink":
      return { ...state, blink: null };
  }
}
