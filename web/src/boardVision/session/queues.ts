import {
  buildQueue,
  SESSION_SIZE,
  SQUARES,
  SQUARE_STEP_IDS,
  type Progress,
  type Prompt,
  type Random,
  type SessionId,
  type SquareStepId,
} from "../mastery";

export type SquareSessionId = SquareStepId | "check" | "mix";

export function isSquareSession(id: SessionId): id is SquareSessionId {
  return id !== "play";
}

export function isMixed(id: SquareSessionId): id is "check" | "mix" {
  return id === "check" || id === "mix";
}

function pick<T>(items: readonly T[], random: Random): T {
  return items[Math.floor(random() * items.length)]!;
}

export function startQueue(
  id: SquareSessionId,
  progress: Progress,
  today: number,
  random: Random = Math.random,
): Prompt[] {
  if (!isMixed(id)) return buildQueue(progress, id, today, random);
  return Array.from({ length: SESSION_SIZE }, () => ({
    step: pick(SQUARE_STEP_IDS, random),
    item: pick(SQUARES, random),
  }));
}
