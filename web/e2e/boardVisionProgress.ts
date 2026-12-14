import {
  dayNumber,
  itemsOf,
  newProgress,
  SESSION_IDS,
  STEP_IDS,
  type Progress,
  type SessionId,
} from "../src/boardVision/mastery";
import { boardVisionStore } from "../src/test/boardVisionStore";
import type { BoardVisionAnswers } from "../src/lib/endpoints";

const SESSION_PATH = "/board-vision/session/";

export function unlocking(id: SessionId): Progress {
  const today = dayNumber(new Date());
  const fresh = newProgress(today);
  const at = STEP_IDS.findIndex((stepId) => stepId === id);
  const mastered = at < 0 ? STEP_IDS : STEP_IDS.slice(0, at);
  const steps = { ...fresh.steps };
  for (const stepId of mastered) {
    steps[stepId] = Object.fromEntries(
      itemsOf(stepId).map((key) => [
        key,
        {
          state: "mastered" as const,
          run: 3,
          runDays: 2,
          lastDay: today - 1,
          due: today + 14,
        },
      ]),
    );
  }
  return { steps, checkAt: id === "check" ? today : fresh.checkAt };
}

export function unlockingFor(path: string) {
  const id = path.startsWith(SESSION_PATH)
    ? SESSION_IDS.find((known) => known === path.slice(SESSION_PATH.length))
    : undefined;
  return id ? unlocking(id) : undefined;
}

export function answerBoardVision(progress?: Progress) {
  const store = boardVisionStore(progress);
  return {
    store,
    answers: {
      "GET /board-vision/progress": () => ({ data: store.view() }),
      "POST /board-vision/answers": (body: unknown) => ({
        data: store.answer(body as BoardVisionAnswers),
      }),
    },
  };
}
