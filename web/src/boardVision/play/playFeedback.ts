import { KINDS, type KindId, type MasteryState } from "../mastery";
import { rightFeedback, type Feedback } from "../session/feedback";

export function kindLabel(kind: KindId) {
  return KINDS.find(({ id }) => id === kind)!.label;
}

export function playRight(
  ms: number,
  from: MasteryState,
  to: MasteryState,
  kind: KindId,
): Feedback {
  const { ok, parts } = rightFeedback(ms, from, to, kindLabel(kind));
  return {
    ok,
    parts: parts.map((part) =>
      typeof part === "string" || !("square" in part)
        ? part
        : { strong: part.square },
    ),
  };
}

export function playMissed(san: string): Feedback {
  return {
    ok: false,
    parts: [
      { strong: "Not that one." },
      " The blue arrow shows ",
      { square: san },
      ".",
    ],
  };
}
