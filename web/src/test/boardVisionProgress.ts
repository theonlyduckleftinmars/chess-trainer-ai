import { act } from "@testing-library/react";
import {
  dayNumber,
  itemsOf,
  newProgress,
  SQUARES,
  STEP_IDS,
  type Item,
  type MasteryState,
  type Progress,
  type SessionId,
  type StepId,
} from "@/boardVision/mastery";
import { PROGRESS_KEY } from "@/boardVision/useBoardVisionProgress";
import { getQueryClient } from "./helpers";

export const today = () => dayNumber(new Date());

export function item(state: MasteryState, due = 0): Item {
  const run = state === "known" || state === "mastered" ? 3 : 1;
  return { state, run, days: state === "mastered" ? [1, 2] : [1], due };
}

export function allMastered(id: StepId): Record<string, Item> {
  return Object.fromEntries(
    itemsOf(id).map((key) => [key, item("mastered", today() + 14)]),
  );
}

export function squares(
  counts: Partial<Record<MasteryState, number>>,
  due: readonly string[] = [],
): Record<string, Item> {
  const order: MasteryState[] = ["mastered", "known", "learning"];
  const table: Record<string, Item> = {};
  let at = 0;
  for (const state of order) {
    for (let n = 0; n < (counts[state] ?? 0); n += 1) {
      const square = SQUARES[at++]!;
      table[square] = item(state, due.includes(square) ? today() : today() + 5);
    }
  }
  return table;
}

export function progressWith(
  steps: Partial<Record<StepId, Record<string, Item>>>,
  checkIn = 21,
): Progress {
  const fresh = newProgress(today());
  return {
    checkAt: today() + checkIn,
    steps: Object.fromEntries(
      STEP_IDS.map((id) => [id, { ...fresh.steps[id], ...steps[id] }]),
    ) as Progress["steps"],
  };
}

export function unlocking(id: SessionId): Progress {
  const at = STEP_IDS.findIndex((stepId) => stepId === id);
  const before = at < 0 ? STEP_IDS : STEP_IDS.slice(0, at);
  return progressWith(
    Object.fromEntries(before.map((stepId) => [stepId, allMastered(stepId)])),
    id === "check" ? 0 : 21,
  );
}

export function showProgress(progress: Progress) {
  act(() => {
    getQueryClient().setQueryData(PROGRESS_KEY, progress);
  });
}
