import { LazyMotion, m } from "motion/react";
import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
  type Ref,
} from "react";
import { useReducedMotion } from "@/review/useReducedMotion";

export const EASE = [0.22, 0.7, 0.2, 1] as const;
export const SETTLE = { type: "spring", bounce: 0, duration: 0.5 } as const;
export const SNAP = { duration: 0 } as const;
const FADE = { duration: 0.24, ease: EASE } as const;

const Loaded = createContext(false);

export function useMoves() {
  const loaded = useContext(Loaded);
  const reduced = useReducedMotion();
  return loaded && !reduced;
}

export function PuzzleMotion({ children }: { children: ReactNode }) {
  const [loaded, setLoaded] = useState(false);
  const load = useCallback(
    () =>
      import("@/lib/motionFeatures").then((module) => {
        setLoaded(true);
        return module.default;
      }),
    [],
  );

  return (
    <LazyMotion features={load}>
      <Loaded value={loaded}>{children}</Loaded>
    </LazyMotion>
  );
}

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
