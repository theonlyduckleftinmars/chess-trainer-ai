export const QUICK_MS = 3000;
export const SESSION_SIZE = 20;
export const WORKING_SET = 7;
export const REQUEUE_GAP = 3;
export const KNOWN_DUE_DAYS = 1;
export const MASTERED_DUE_DAYS = 21;
export const CHECK_EVERY_DAYS = 21;
const RUN_CAP = 3;
const DAYS_TO_MASTER = 2;
const DAY_MS = 86_400_000;
const FILES = "abcdefgh";

export const STATES = ["new", "learning", "known", "mastered"] as const;
export type MasteryState = (typeof STATES)[number];
export type Item = {
  readonly state: MasteryState;
  readonly run: number;
  readonly runDays: number;
  readonly lastDay: number | null;
  readonly due: number;
};

export const newItem: Item = {
  state: "new",
  run: 0,
  runDays: 0,
  lastDay: null,
  due: 0,
};

export const SQUARE_STEP_IDS = ["fw", "nw", "fb", "nb"] as const;
export const STEP_IDS = [...SQUARE_STEP_IDS, "play"] as const;
export const SESSION_IDS = [...STEP_IDS, "check", "mix"] as const;
export type SquareStepId = (typeof SQUARE_STEP_IDS)[number];
export type StepId = (typeof STEP_IDS)[number];
export type SessionId = (typeof SESSION_IDS)[number];
export type Side = "white" | "black";
export type Step = {
  readonly id: StepId;
  readonly mode: "find" | "name" | "play";
  readonly side?: Side;
  readonly title: string;
  readonly sub: string;
};

export const STEPS: readonly Step[] = [
  {
    id: "fw",
    mode: "find",
    side: "white",
    title: "Find the square",
    sub: "White's side",
  },
  {
    id: "nw",
    mode: "name",
    side: "white",
    title: "Name the square",
    sub: "White's side",
  },
  {
    id: "fb",
    mode: "find",
    side: "black",
    title: "Find the square",
    sub: "Black's side",
  },
  {
    id: "nb",
    mode: "name",
    side: "black",
    title: "Name the square",
    sub: "Black's side",
  },
  {
    id: "play",
    mode: "play",
    title: "Play the move",
    sub: "Openings, by kind of move",
  },
];

export const KINDS = [
  { id: "pawn", label: "Pawn moves" },
  { id: "piece", label: "Piece moves" },
  { id: "capture", label: "Captures" },
  { id: "castle", label: "Castling" },
  { id: "check", label: "Checks" },
] as const;
export type KindId = (typeof KINDS)[number]["id"];

export const SQUARES: readonly string[] = [...FILES].flatMap((file) =>
  Array.from({ length: 8 }, (_, rank) => `${file}${rank + 1}`),
);

export function stepOf(id: StepId) {
  const step = STEPS.find((candidate) => candidate.id === id);
  if (!step) throw new RangeError(`no step ${id}`);
  return step;
}

export function itemsOf(id: StepId): readonly string[] {
  return id === "play" ? KINDS.map((kind) => kind.id) : SQUARES;
}

export type Table = Readonly<Record<string, Item>>;
export type Progress = {
  readonly steps: Readonly<Record<StepId, Table>>;
  readonly checkAt: number;
};

function freshTable(id: StepId): Table {
  return Object.fromEntries(itemsOf(id).map((key) => [key, newItem]));
}

export function newProgress(today: number): Progress {
  return {
    steps: Object.fromEntries(
      STEP_IDS.map((id) => [id, freshTable(id)]),
    ) as Record<StepId, Table>,
    checkAt: today + CHECK_EVERY_DAYS,
  };
}

export function dayNumber(date: Date) {
  return Math.floor(
    (date.getTime() - date.getTimezoneOffset() * 60_000) / DAY_MS,
  );
}

const rank = (state: MasteryState) => STATES.indexOf(state);

export function next(item: Item, ok: boolean, ms: number, today: number): Item {
  if (!ok) return { ...newItem, state: "learning", due: today };
  if (ms > QUICK_MS) {
    return item.state === "new"
      ? { ...newItem, state: "learning", due: today }
      : item;
  }
  const newDay = item.lastDay === null || today > item.lastDay;
  const run = Math.min(item.run + 1, RUN_CAP);
  const runDays = Math.min(item.runDays + (newDay ? 1 : 0), RUN_CAP);
  const state: MasteryState =
    run < RUN_CAP
      ? "learning"
      : runDays >= DAYS_TO_MASTER
        ? "mastered"
        : "known";
  const wait =
    state === "mastered"
      ? MASTERED_DUE_DAYS
      : state === "known"
        ? KNOWN_DUE_DAYS
        : 0;
  return {
    state,
    run,
    runDays,
    lastDay: newDay ? today : item.lastDay,
    due: today + wait,
  };
}

export function tally(table: Table): Record<MasteryState, number> {
  const counts = { new: 0, learning: 0, known: 0, mastered: 0 };
  for (const item of Object.values(table)) counts[item.state] += 1;
  return counts;
}

export function stepDone(progress: Progress, id: StepId) {
  return itemsOf(id).every(
    (key) => progress.steps[id][key]?.state === "mastered",
  );
}

export function allMastered(progress: Progress) {
  return STEP_IDS.every((id) => stepDone(progress, id));
}

export function currentStep(progress: Progress): StepId | null {
  return STEP_IDS.find((id) => !stepDone(progress, id)) ?? null;
}

export type StepStatus = "done" | "current" | "open" | "locked";

function started(progress: Progress, id: StepId) {
  return Object.values(progress.steps[id]).some((item) => item.state !== "new");
}

export function stepOpen(progress: Progress, id: StepId) {
  return (
    started(progress, id) ||
    STEP_IDS.slice(0, STEP_IDS.indexOf(id)).every((earlier) =>
      stepDone(progress, earlier),
    )
  );
}

export function stepStatus(progress: Progress, id: StepId): StepStatus {
  if (stepDone(progress, id)) return "done";
  if (id === currentStep(progress)) return "current";
  return stepOpen(progress, id) ? "open" : "locked";
}

export function sessionOpen(progress: Progress, id: SessionId, today: number) {
  if (id === "check") {
    return allMastered(progress) && progress.checkAt - today <= 0;
  }
  if (id === "mix") return allMastered(progress);
  return stepOpen(progress, id);
}

export function sessionAfter(
  progress: Progress,
  id: SessionId,
  today: number,
): SessionId | null {
  return sessionOpen(progress, id, today) ? id : currentStep(progress);
}

export function stepBefore(id: SessionId) {
  const at = STEP_IDS.findIndex((stepId) => stepId === id);
  const number = at < 0 ? STEPS.length : at;
  return { number, step: STEPS[number - 1]! };
}

export function dueItems(progress: Progress, id: StepId, today: number) {
  const table = progress.steps[id];
  return itemsOf(id).filter((key) => {
    const item = table[key];
    return item && rank(item.state) >= rank("known") && item.due <= today;
  });
}

export function applyAnswer(
  progress: Progress,
  id: StepId,
  key: string,
  ok: boolean,
  ms: number,
  today: number,
): Progress {
  const table = progress.steps[id];
  if (!itemsOf(id).includes(key))
    throw new RangeError(`no item ${key} in ${id}`);
  const updated: Progress = {
    ...progress,
    steps: {
      ...progress.steps,
      [id]: { ...table, [key]: next(table[key] ?? newItem, ok, ms, today) },
    },
  };
  return allMastered(updated)
    ? { ...updated, checkAt: today + CHECK_EVERY_DAYS }
    : updated;
}

export function kindOf(san: string): KindId {
  if (san.startsWith("O-O")) return "castle";
  if (san.includes("+") || san.includes("#")) return "check";
  if (san.includes("x")) return "capture";
  return /^[a-h]/.test(san) ? "pawn" : "piece";
}

export type Prompt = { readonly step: SquareStepId; readonly item: string };
export type Random = () => number;

export function shuffled<T>(items: readonly T[], random: Random): T[] {
  return items
    .map((item) => [random(), item] as const)
    .sort((a, b) => a[0] - b[0])
    .map(([, item]) => item);
}

function spread(queue: readonly string[]) {
  const out = [...queue];
  for (let at = 1; at < out.length; at += 1) {
    if (out[at] !== out[at - 1]) continue;
    const other = out.findIndex((item, k) => k > at && item !== out[at - 1]);
    if (other > 0) [out[at], out[other]] = [out[other]!, out[at]!];
  }
  return out;
}

export function buildQueue(
  progress: Progress,
  id: SquareStepId,
  today: number,
  random: Random = Math.random,
): Prompt[] {
  const table = progress.steps[id];
  const side = stepOf(id).side;
  const near = (square: string) =>
    side === "white" ? Number(square[1]) : 9 - Number(square[1]);
  const ordered = [...SQUARES].sort((a, b) => near(a) - near(b));
  const stateOf = (square: string) => table[square]?.state ?? "new";
  const due = dueItems(progress, id, today);
  const learning = ordered
    .filter((square) => stateOf(square) === "learning")
    .slice(0, WORKING_SET);
  const fresh = ordered
    .filter((square) => stateOf(square) === "new")
    .slice(0, Math.max(0, WORKING_SET - learning.length));
  const working = [...learning, ...fresh];
  let queue = [
    ...shuffled([...due, ...working], random),
    ...shuffled(working, random),
    ...shuffled(working, random),
  ];
  if (queue.length < SESSION_SIZE) {
    const seen = new Set(queue);
    queue = [
      ...queue,
      ...shuffled(
        SQUARES.filter((square) => !seen.has(square)),
        random,
      ),
    ];
  }
  return spread(queue)
    .slice(0, SESSION_SIZE)
    .map((item) => ({ step: id, item }));
}

export function requeue(
  queue: readonly Prompt[],
  at: number,
  prompt: Prompt,
): Prompt[] {
  const slot = at + REQUEUE_GAP;
  if (slot >= SESSION_SIZE) return [...queue];
  return [...queue.slice(0, slot), prompt, ...queue.slice(slot)].slice(
    0,
    SESSION_SIZE,
  );
}
