import {
  allMastered,
  applyAnswer,
  dayNumber,
  newProgress,
  STEP_IDS,
  type Progress,
} from "../boardVision/mastery";
import { dayIso, isoDay, stageOf } from "../boardVision/saved";
import type { BoardVisionAnswers, SavedBoardVision } from "../lib/endpoints";

const DAY_MS = 86_400_000;

function localNoon(day: number) {
  const date = new Date(day * DAY_MS);
  return new Date(
    date.getUTCFullYear(),
    date.getUTCMonth(),
    date.getUTCDate(),
    12,
  ).toISOString();
}

export function savedFrom(progress: Progress): SavedBoardVision {
  return {
    items: STEP_IDS.flatMap((id) =>
      Object.entries(progress.steps[id])
        .filter(([, item]) => item.state !== "new")
        .map(([name, item]) => ({
          ...stageOf(id),
          item: name,
          state: item.state as "learning" | "known" | "mastered",
          run: item.run,
          run_days: item.runDays,
          last_day: item.lastDay === null ? null : dayIso(item.lastDay),
          due_on: dayIso(item.due),
        })),
    ),
    next_check_at: allMastered(progress) ? localNoon(progress.checkAt) : null,
  };
}

export function boardVisionStore(
  start: Progress = newProgress(dayNumber(new Date())),
) {
  let progress = start;
  const bodies: BoardVisionAnswers[] = [];
  return {
    bodies,
    use(next: Progress) {
      progress = next;
    },
    view: () => savedFrom(progress),
    answer(body: BoardVisionAnswers) {
      bodies.push(body);
      const day = isoDay(body.played_on);
      progress = body.answers.reduce((current, answer) => {
        const id = STEP_IDS.find((step) => {
          const stage = stageOf(step);
          return stage.skill === answer.skill && stage.side === answer.side;
        });
        if (!id) throw new RangeError(`no stage for ${answer.skill}`);
        return applyAnswer(
          current,
          id,
          answer.item,
          answer.right,
          answer.ms,
          day,
        );
      }, progress);
      return savedFrom(progress);
    },
  };
}

export type BoardVisionStore = ReturnType<typeof boardVisionStore>;
