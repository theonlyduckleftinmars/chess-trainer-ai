import { useEffect, useRef } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import type { ApiError } from "@/lib/api";
import { useReducedMotion } from "@/review/useReducedMotion";

export function CheckFailure({ error }: { error: ApiError }) {
  const notice = useRef<HTMLDivElement>(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    notice.current?.scrollIntoView({
      block: "nearest",
      behavior: reducedMotion ? "instant" : "smooth",
    });
  }, [error, reducedMotion]);

  return (
    <div ref={notice} className="scroll-mb-4">
      <FailureNotice error={error} />
    </div>
  );
}
