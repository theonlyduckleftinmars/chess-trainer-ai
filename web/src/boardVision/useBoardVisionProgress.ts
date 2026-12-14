import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import {
  applyAnswer,
  dayNumber,
  newProgress,
  rescheduleCheck,
  type Progress,
  type StepId,
} from "./mastery";

export const PROGRESS_KEY = ["board-vision", "progress"] as const;

export function useBoardVisionProgress() {
  const queryClient = useQueryClient();
  const today = dayNumber(new Date());
  const { data: progress } = useQuery({
    queryKey: PROGRESS_KEY,
    queryFn: () => newProgress(today),
    initialData: () => newProgress(today),
    staleTime: Infinity,
    gcTime: Infinity,
  });

  const answer = useCallback(
    (id: StepId, item: string, ok: boolean, ms: number) =>
      queryClient.setQueryData<Progress>(PROGRESS_KEY, (current) =>
        applyAnswer(current ?? newProgress(today), id, item, ok, ms, today),
      ),
    [queryClient, today],
  );

  const scheduleCheck = useCallback(
    () =>
      queryClient.setQueryData<Progress>(PROGRESS_KEY, (current) =>
        rescheduleCheck(current ?? newProgress(today), today),
      ),
    [queryClient, today],
  );

  return { progress, today, answer, scheduleCheck };
}
