import type { MasteryState } from "./mastery";

export const STATE_NAMES: Readonly<Record<MasteryState, string>> = {
  new: "New",
  learning: "Learning",
  known: "Known",
  mastered: "Mastered",
};

const RING = 13.5;
const SOLID = 16.25;
const RING_WIDTH = 5.5;

export function Mark({ state }: { state: MasteryState }) {
  if (state === "new") return null;
  if (state === "mastered") {
    return <circle cx={50} cy={50} r={SOLID} className="fill-board-ink" />;
  }
  return (
    <>
      <circle
        cx={50}
        cy={50}
        r={RING}
        strokeWidth={RING_WIDTH}
        className="fill-none stroke-board-ink"
      />
      {state === "known" && (
        <path d="M50 36.5a13.5 13.5 0 0 0 0 27z" className="fill-board-ink" />
      )}
    </>
  );
}

export function StateChip({ state }: { state: MasteryState }) {
  return (
    <span
      aria-hidden="true"
      className="block size-7 rounded-board bg-square-light shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--square-dark)_70%,transparent)]"
    >
      <svg viewBox="20 20 60 60" className="size-full">
        <Mark state={state} />
      </svg>
    </span>
  );
}
