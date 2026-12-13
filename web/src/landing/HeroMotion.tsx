import { LazyMotion, m } from "motion/react";
import {
  createContext,
  Fragment,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useReducedMotion } from "@/review/useReducedMotion";

const loadFeatures = () =>
  import("@/lib/motionFeatures").then((module) => module.default);

const WORD_EASE = [0.22, 0.7, 0.2, 1] as const;
const SETTLE_EASE = [0.22, 1, 0.36, 1] as const;
const WORD_STEP_S = 0.08;
const LEAD_DELAY_S = 0.5;
const LEAD_STEP_S = 0.06;
const FAILSAFE_MS = 3000;

let played = false;

interface Entering {
  active: boolean;
  started: () => void;
}

const EnteringContext = createContext<Entering>({
  active: false,
  started: () => undefined,
});

export function Entrance({ children }: { children: ReactNode }) {
  const reduced = useReducedMotion();
  const [run] = useState(() => !played && !reduced);
  const [failed, setFailed] = useState(false);
  const began = useRef(false);

  useEffect(() => {
    played = true;
    if (!run) return;
    const timer = setTimeout(() => {
      if (!began.current) setFailed(true);
    }, FAILSAFE_MS);
    return () => clearTimeout(timer);
  }, [run]);

  const value = {
    active: run && !failed,
    started: () => {
      began.current = true;
    },
  };

  return (
    <LazyMotion features={loadFeatures}>
      <EnteringContext value={value}>{children}</EnteringContext>
    </LazyMotion>
  );
}

export function RiseWords({ text }: { text: string }) {
  const { active, started } = useContext(EnteringContext);

  return text.split(" ").map((word, index) => (
    <Fragment key={index}>
      <span className="-my-[0.08em] inline-block overflow-hidden py-[0.08em] align-bottom">
        {active ? (
          <m.span
            className="inline-block"
            initial={{ y: "110%" }}
            animate={{ y: 0 }}
            transition={{
              duration: 0.7,
              delay: index * WORD_STEP_S,
              ease: WORD_EASE,
            }}
            onAnimationStart={started}
          >
            {word}
          </m.span>
        ) : (
          word
        )}
      </span>{" "}
    </Fragment>
  ));
}

export function Rise({
  order,
  className,
  children,
}: {
  order: number;
  className?: string;
  children: ReactNode;
}) {
  const { active, started } = useContext(EnteringContext);
  if (!active) return <div className={className}>{children}</div>;

  return (
    <m.div
      className={className}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{
        duration: 0.52,
        delay: LEAD_DELAY_S + order * LEAD_STEP_S,
        ease: WORD_EASE,
      }}
      onAnimationStart={started}
    >
      {children}
    </m.div>
  );
}

export function Settle({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  const { active, started } = useContext(EnteringContext);
  if (!active) return <div className={className}>{children}</div>;

  return (
    <m.div
      className={className}
      initial={{ opacity: 0, scale: 0.98 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.9, delay: 0.2, ease: SETTLE_EASE }}
      onAnimationStart={started}
    >
      {children}
    </m.div>
  );
}
