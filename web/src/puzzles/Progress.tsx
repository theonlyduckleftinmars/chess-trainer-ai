import { m } from "motion/react";
import { useRef } from "react";
import { Mono } from "@/components/Mono";
import { useMoves } from "@/lib/MotionProvider";
import { cn } from "@/lib/utils";
import { EASE, SNAP } from "./motion";
import { Stage } from "./Stage";

const FILL = { duration: 0.45, ease: EASE } as const;
const ROLL = { duration: 0.3, ease: EASE } as const;

function Segment({ done, current }: { done: boolean; current: boolean }) {
  const moves = useMoves();

  return (
    <span
      data-segment={done ? "solved" : current ? "current" : "open"}
      className={cn(
        "relative h-1.5 flex-1 overflow-hidden rounded-full bg-ink/10",
        current && "shadow-[inset_0_0_0_1.5px_var(--ink)]",
      )}
    >
      <m.i
        className={cn(
          "absolute inset-0 origin-left rounded-[inherit] bg-ink",
          done ? "scale-x-100" : "scale-x-0",
        )}
        initial={false}
        animate={{ scaleX: done ? 1 : 0 }}
        transition={moves ? FILL : SNAP}
      />
    </span>
  );
}

function Label({
  index,
  total,
  focus,
}: {
  index: number;
  total: number;
  focus: boolean;
}) {
  const moves = useMoves();
  const first = useRef(index);
  const rolls = moves && index !== first.current;

  return (
    <Stage
      key={index}
      focus={focus}
      className="inline-grid overflow-hidden text-small font-medium lg:text-small"
    >
      <m.span
        initial={rolls ? { y: "100%", opacity: 0 } : false}
        animate={{ y: 0, opacity: 1 }}
        transition={ROLL}
      >
        {`Puzzle ${index + 1} of ${total}`}
      </m.span>
    </Stage>
  );
}

export function Progress({
  index,
  total,
  solved,
  focus,
}: {
  index: number;
  total: number;
  solved: readonly number[];
  focus: boolean;
}) {
  const count = solved.length;
  const spoken = `Puzzle ${index + 1} of ${total}, ${count === 0 ? "none solved yet" : `${count} solved`}`;

  return (
    <div className="grid max-w-[32.5rem] gap-2">
      <div className="flex items-baseline justify-between gap-4 text-small">
        <Label index={index} total={total} focus={focus} />
        <span className="text-muted">
          <Mono>{count}</Mono> solved in this set
        </span>
      </div>
      <div
        role="progressbar"
        aria-label="Puzzles in this set"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={count}
        aria-valuetext={spoken}
        className="flex gap-1.5"
      >
        {Array.from({ length: total }, (_, at) => (
          <Segment key={at} done={solved.includes(at)} current={at === index} />
        ))}
      </div>
    </div>
  );
}
