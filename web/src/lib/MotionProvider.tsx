import { LazyMotion, MotionConfig } from "motion/react";
import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";
import { useReducedMotion } from "@/review/useReducedMotion";

const Loaded = createContext(false);

export function useMoves() {
  const loaded = useContext(Loaded);
  const reduced = useReducedMotion();
  return loaded && !reduced;
}

export function MotionProvider({ children }: { children: ReactNode }) {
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
    <MotionConfig reducedMotion="user">
      <LazyMotion features={load}>
        <Loaded value={loaded}>{children}</Loaded>
      </LazyMotion>
    </MotionConfig>
  );
}
