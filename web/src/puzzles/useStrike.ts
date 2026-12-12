import { useState } from "react";
import { claimStrike } from "@/components/strike/clock";
import type { Checked } from "@/lib/puzzles";
import { useReducedMotion } from "@/review/useReducedMotion";
import type { Session } from "./session";
import { settleScroll } from "./settle";
import { strikeFor } from "./words";

export function useStrike(session: Session) {
  const reducedMotion = useReducedMotion();
  const [banded, setBanded] = useState(false);
  const { ended, last, hints } = session;
  const words = ended && last ? strikeFor(last.result, hints) : null;

  return {
    words,
    banded: banded && words !== null,
    begin: (checked: Checked) => {
      if (strikeFor(checked.result, hints) && !reducedMotion) {
        setBanded(claimStrike());
      }
    },
    end: () => {
      setBanded(false);
      settleScroll();
    },
  };
}
