import { m } from "motion/react";
import { useReducedMotion } from "./useReducedMotion";

const DIGITS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9] as const;
const SPRING = { type: "spring", stiffness: 280, damping: 30 } as const;

function Column({ digit }: { digit: number }) {
  return (
    <span
      aria-hidden="true"
      className="inline-block h-[1em] overflow-hidden leading-none"
    >
      <m.span
        className="grid"
        initial={false}
        animate={{ y: `${-digit}em` }}
        transition={SPRING}
      >
        {DIGITS.map((figure) => (
          <span key={figure} className="h-[1em] text-center">
            {figure}
          </span>
        ))}
      </m.span>
    </span>
  );
}

export function SlidingNumber({ value }: { value: number }) {
  const reduced = useReducedMotion();
  const text = String(Math.max(0, Math.round(value)));
  if (reduced) return <span data-sliding-number="">{text}</span>;

  const columns = [...text].map((figure, index) => ({
    digit: Number(figure),
    place: text.length - index,
  }));
  return (
    <span data-sliding-number="" className="inline-flex">
      <span className="sr-only">{text}</span>
      {columns.map(({ digit, place }) => (
        <Column key={place} digit={digit} />
      ))}
    </span>
  );
}
