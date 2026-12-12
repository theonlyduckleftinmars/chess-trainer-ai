import { m } from "motion/react";
import { EASE_IN, seconds, STRIKE_MS } from "./timing";

const PLATE_OFFSET = "0.09em";
const NO_OFFSET = "0em";

export function StrikeWord({ word }: { word: string }) {
  return (
    <m.span
      className="flex"
      initial={{ scale: 1.12, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={{
        delay: seconds(STRIKE_MS.word),
        scale: { duration: seconds(STRIKE_MS.snap), ease: EASE_IN },
        opacity: { duration: 0 },
      }}
    >
      <span
        data-strike="word"
        className="relative inline-block -skew-x-8 text-[clamp(2rem,9vw,3.5rem)] leading-none font-black tracking-[-0.01em] whitespace-nowrap font-stretch-[62%]"
      >
        <m.span
          data-strike="plate"
          className="absolute inset-0 text-spot"
          initial={{ x: NO_OFFSET, y: NO_OFFSET }}
          animate={{ x: PLATE_OFFSET, y: PLATE_OFFSET }}
          transition={{
            delay: seconds(STRIKE_MS.word + STRIKE_MS.plateLag),
            duration: 0,
          }}
        >
          {word}
        </m.span>
        <span className="relative">{word}</span>
      </span>
    </m.span>
  );
}
