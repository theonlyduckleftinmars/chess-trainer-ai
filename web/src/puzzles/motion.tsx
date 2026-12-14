import { m } from "motion/react";
import type { ReactNode, Ref } from "react";
import { useMoves } from "@/lib/MotionProvider";

export const EASE = [0.22, 0.7, 0.2, 1] as const;
export const SETTLE = { type: "spring", bounce: 0, duration: 0.5 } as const;
export const SNAP = { duration: 0 } as const;
const FADE = { duration: 0.24, ease: EASE } as const;

export function Settle({
  rise,
  ref,
  className,
  children,
}: {
  rise: number;
  ref?: Ref<HTMLDivElement>;
  className?: string;
  children: ReactNode;
}) {
  const moves = useMoves();

  return (
    <m.div
      ref={ref}
      initial={
        moves ? { opacity: 0, transform: `translateY(${rise}px)` } : false
      }
      animate={{ opacity: 1, transform: "translateY(0px)" }}
      transition={SETTLE}
      className={className}
    >
      {children}
    </m.div>
  );
}

export function FadeIn({
  show,
  className,
  children,
}: {
  show: boolean;
  className?: string;
  children: ReactNode;
}) {
  const moves = useMoves();

  return (
    <m.div
      initial={show && moves ? { opacity: 0 } : false}
      animate={{ opacity: 1 }}
      transition={FADE}
      className={className}
    >
      {children}
    </m.div>
  );
}
