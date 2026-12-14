import type { BoardVisionAnswers, SavedBoardVision } from "@/lib/endpoints";
import {
  CHECK_EVERY_DAYS,
  dayNumber,
  itemsOf,
  newProgress,
  stepOf,
  STEP_IDS,
  type Item,
  type Progress,
  type StepId,
} from "./mastery";

export const PROGRESS_KEY = ["board-vision", "progress"] as const;
const DAY_MS = 86_400_000;

export type Entry = {
  readonly step: StepId;
  readonly item: string;
  readonly ok: boolean;
  readonly ms: number;
};

type Row = SavedBoardVision["items"][number];

export function isoDay(iso: string) {
  return Date.parse(`${iso}T00:00:00Z`) / DAY_MS;
}

export function dayIso(day: number) {
  return new Date(day * DAY_MS).toISOString().slice(0, 10);
}

export function stageOf(id: StepId) {
  const { mode, side } = stepOf(id);
  return {
    skill: mode === "play" ? ("move" as const) : mode,
    side: side ?? ("white" as const),
  };
}

function itemOf(row: Row): Item {
  return {
    state: row.state,
    run: row.run,
    runDays: row.run_days,
    lastDay: row.last_day === null ? null : isoDay(row.last_day),
    due: isoDay(row.due_on),
  };
}

function tableOf(id: StepId, saved: SavedBoardVision, fresh: Progress) {
  const { skill, side } = stageOf(id);
  const rows = saved.items.filter(
    (row) =>
      row.skill === skill &&
      row.side === side &&
      itemsOf(id).includes(row.item),
  );
  return {
    ...fresh.steps[id],
    ...Object.fromEntries(rows.map((row) => [row.item, itemOf(row)])),
  };
}

export function progressFromSaved(
  saved: SavedBoardVision,
  today: number,
): Progress {
  const fresh = newProgress(today);
  return {
    steps: Object.fromEntries(
      STEP_IDS.map((id) => [id, tableOf(id, saved, fresh)]),
    ) as Progress["steps"],
    checkAt: saved.next_check_at
      ? dayNumber(new Date(saved.next_check_at))
      : today + CHECK_EVERY_DAYS,
  };
}

export function answersBody(
  entries: readonly Entry[],
  day: number,
): BoardVisionAnswers {
  return {
    answers: entries.map(({ step, item, ok, ms }) => ({
      ...stageOf(step),
      item,
      right: ok,
      ms,
    })),
    played_on: dayIso(day),
  };
}
