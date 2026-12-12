import { domAnimation, LazyMotion, m } from "motion/react";
import { useReducedMotion } from "@/review/useReducedMotion";
import { Bolt } from "./Bolt";
import { seconds, STRIKE_MS } from "./timing";

export function Sticker({ word }: { word: string }) {
  const reducedMotion = useReducedMotion();
  return (
    <LazyMotion features={domAnimation} strict>
      <m.span
        aria-hidden="true"
        data-strike="sticker"
        className="inline-flex -rotate-4 items-center gap-1.5 rounded-md border-2 border-foreground bg-paper px-2 py-0.5 text-xl leading-none font-black tracking-[-0.01em] whitespace-nowrap text-foreground font-stretch-[62%]"
        initial={{ opacity: reducedMotion ? 0 : 1 }}
        animate={{ opacity: 1 }}
        transition={{ duration: seconds(STRIKE_MS.fade) }}
      >
        <Bolt className="h-7 w-3.5 fill-spot" />
        {word}
      </m.span>
    </LazyMotion>
  );
}
