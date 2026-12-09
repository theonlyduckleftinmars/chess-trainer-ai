import { useState } from "react";

export function useEnded(active: boolean) {
  const [was, setWas] = useState(active);
  const [ended, setEnded] = useState(0);
  if (active !== was) {
    setWas(active);
    if (!active) setEnded(ended + 1);
  }
  return ended;
}
