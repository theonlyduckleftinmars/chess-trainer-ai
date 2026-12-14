import { QUICK_MS, STATES, type MasteryState } from "../mastery";

export type FeedbackPart =
  | string
  | { readonly square: string }
  | { readonly strong: string };
export type Feedback = {
  readonly ok: boolean;
  readonly parts: readonly FeedbackPart[];
};

export const INTRO: Feedback = {
  ok: false,
  parts: [
    "Answer at your pace. Quick answers, about 3 seconds, count toward mastery.",
  ],
};

const rank = (state: MasteryState) => STATES.indexOf(state);

export function plain(feedback: Feedback) {
  return feedback.parts
    .map((part) =>
      typeof part === "string"
        ? part
        : "square" in part
          ? part.square
          : part.strong,
    )
    .join("");
}

export function rightFeedback(
  ms: number,
  from: MasteryState,
  to: MasteryState,
  square: string,
): Feedback {
  if (ms > QUICK_MS) {
    return {
      ok: true,
      parts: [
        `Right, ${(ms / 1000).toFixed(1)} s. Quick answers count toward mastery.`,
      ],
    };
  }
  if (to === "mastered" && from !== "mastered") {
    return { ok: true, parts: ["Right. ", { square }, " mastered."] };
  }
  if (to === "known" && rank(from) < rank("known")) {
    return { ok: true, parts: ["Right. ", { square }, " moved up to known."] };
  }
  return { ok: true, parts: ["Right."] };
}

export function missedFeedback(square: string, requeued: boolean): Feedback {
  return {
    ok: false,
    parts: [
      "Missed. That was ",
      { square },
      requeued ? ". It comes back in a moment." : ".",
    ],
  };
}
