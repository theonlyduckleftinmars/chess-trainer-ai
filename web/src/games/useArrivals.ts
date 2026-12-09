import { useState } from "react";
import { isRunning, type Sync } from "@/lib/endpoints";
import { useEnded } from "@/lib/useEnded";

export function useArrivals(sync: Sync | null | undefined) {
  const ended = useEnded(isRunning(sync));
  const [seen, setSeen] = useState(ended);
  const [arrivals, setArrivals] = useState(0);
  if (ended !== seen) {
    setSeen(ended);
    if (sync && sync.imported_count > 0) setArrivals(arrivals + 1);
  }
  return arrivals;
}
