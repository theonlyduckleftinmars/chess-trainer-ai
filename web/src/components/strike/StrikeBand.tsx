import { domAnimation, LazyMotion, m } from "motion/react";
import { Bolt } from "./Bolt";
import { StrikeWord } from "./StrikeWord";
import {
  BAND_OUT_AT_MS,
  BAND_TOTAL_MS,
  EASE_IN,
  EASE_OUT,
  seconds,
  STRIKE_MS,
} from "./timing";

const HIDDEN = "inset(0% 100% 0% 0%)";
const SHOWN = "inset(0% 0% 0% 0%)";
const GONE = "inset(0% 0% 0% 100%)";
const BOLT_HIDDEN = "inset(0% 0% 100% 0%)";

export function StrikeBand({
  word,
  onDone,
}: {
  word: string;
  onDone: () => void;
}) {
  return (
    <LazyMotion features={domAnimation} strict>
      <div
        aria-hidden="true"
        inert
        data-strike="overlay"
        className="pointer-events-none absolute inset-0 overflow-hidden"
      >
        <m.div
          data-strike="band"
          className="absolute inset-x-[-1rem] top-1/2 grid h-18 -translate-y-1/2 -skew-x-12 place-items-center bg-primary sm:h-24"
          initial={{ clipPath: HIDDEN }}
          animate={{ clipPath: [HIDDEN, SHOWN, SHOWN, GONE] }}
          transition={{
            duration: seconds(BAND_TOTAL_MS),
            times: [
              0,
              STRIKE_MS.in / BAND_TOTAL_MS,
              BAND_OUT_AT_MS / BAND_TOTAL_MS,
              1,
            ],
            ease: [EASE_IN, "linear", EASE_OUT],
          }}
          onAnimationComplete={onDone}
        >
          <div className="flex skew-x-12 items-center gap-3">
            <m.span
              data-strike="bolt"
              className="flex"
              initial={{ clipPath: BOLT_HIDDEN }}
              animate={{ clipPath: SHOWN }}
              transition={{
                delay: seconds(STRIKE_MS.bolt),
                duration: seconds(STRIKE_MS.boltCut),
                ease: "linear",
              }}
            >
              <Bolt className="h-14 w-7 fill-paper sm:h-18 sm:w-9" />
            </m.span>
            <div
              data-strike="panel"
              className="flex rounded-md bg-paper px-3 py-2 text-foreground"
            >
              <StrikeWord word={word} />
            </div>
          </div>
        </m.div>
      </div>
    </LazyMotion>
  );
}
