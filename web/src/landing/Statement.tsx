import { useLayoutEffect, useRef, useState } from "react";
import { SeverityMark } from "@/components/SeverityMark";
import { cn } from "@/lib/utils";
import { useReducedMotion } from "@/review/useReducedMotion";
import { screen, wrap } from "./styles";

const BODY =
  "Then the review flags the moves that cost you most at your goal rating, and only those get a plain explanation.";
const WORDS = BODY.split(" ");
const START = 0.85;
const END = 0.45;

function litWords(box: DOMRect) {
  const height = window.innerHeight;
  const start = height * START;
  const end = height * END;
  const through = (start - box.top) / Math.max(1, start - end + box.height);
  return Math.round(Math.min(1, Math.max(0, through)) * WORDS.length);
}

function useLitWords(reduced: boolean) {
  const ref = useRef<HTMLParagraphElement>(null);
  const [lit, setLit] = useState(reduced ? WORDS.length : 0);

  useLayoutEffect(() => {
    const element = ref.current;
    if (!element || reduced) {
      setLit(WORDS.length);
      return;
    }
    let frame = 0;
    const update = () => {
      frame = 0;
      setLit(litWords(element.getBoundingClientRect()));
    };
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      cancelAnimationFrame(frame);
    };
  }, [reduced]);

  return { ref, lit };
}

export function Statement() {
  const reduced = useReducedMotion();
  const { ref, lit } = useLitWords(reduced);

  return (
    <section
      id="every-move"
      aria-labelledby="statement-heading"
      className={screen}
    >
      <div className={wrap}>
        <h2
          id="statement-heading"
          className="max-w-[11ch] text-statement text-balance"
        >
          Stockfish checks every move
        </h2>
        <p
          ref={ref}
          className="mt-8 max-w-[34ch] text-[clamp(1.5rem,1.2vw+1.125rem,2rem)] leading-[1.3]"
        >
          {WORDS.map((word, index) => (
            <span
              key={index}
              data-lit={index < lit}
              className={cn(
                "transition-colors duration-150 motion-reduce:transition-none",
                "text-[color-mix(in_oklab,var(--ink)_50%,var(--paper))] data-[lit=true]:text-ink",
              )}
            >
              {word}{" "}
            </span>
          ))}
        </p>
        <p className="mt-8 flex flex-wrap gap-x-8 gap-y-3 text-lg">
          {(["inaccuracy", "mistake", "blunder"] as const).map((severity) => (
            <SeverityMark
              key={severity}
              severity={severity}
              size={14}
              className="font-normal"
            />
          ))}
        </p>
      </div>
    </section>
  );
}
