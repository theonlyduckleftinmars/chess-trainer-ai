import { queryOptions, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useMemo, useState } from "react";
import { getBoardVision } from "@/lib/endpoints";
import { dayNumber, type StepId } from "./mastery";
import { PROGRESS_KEY, progressFromSaved } from "./saved";
import {
  currentProgress,
  flushUnsaved,
  newSession,
  recordAnswer,
  UNSAVED_KEY,
  withUnsaved,
  type Batch,
} from "./saving";

export { PROGRESS_KEY } from "./saved";

const STALE_MS = 60_000;

export const progressQuery = queryOptions({
  queryKey: PROGRESS_KEY,
  queryFn: async ({ signal }) =>
    progressFromSaved(await getBoardVision(signal), dayNumber(new Date())),
  staleTime: STALE_MS,
  refetchOnWindowFocus: false,
});

const unsavedQuery = queryOptions({
  queryKey: UNSAVED_KEY,
  queryFn: (): readonly Batch[] => [],
  initialData: [] as readonly Batch[],
  enabled: false,
  staleTime: Infinity,
  gcTime: Infinity,
});

export function useBoardVisionProgress() {
  const queryClient = useQueryClient();
  const today = dayNumber(new Date());
  const [session] = useState(newSession);
  const { data: saved } = useQuery(progressQuery);
  const { data: unsaved } = useQuery(unsavedQuery);
  const progress = useMemo(
    () => saved && withUnsaved(saved, unsaved),
    [saved, unsaved],
  );

  const answer = useCallback(
    (id: StepId, item: string, ok: boolean, ms: number) => {
      recordAnswer(queryClient, { step: id, item, ok, ms }, today, session);
      return currentProgress(queryClient);
    },
    [queryClient, today, session],
  );

  const flush = useCallback(() => flushUnsaved(queryClient), [queryClient]);

  if (!progress) throw new Error("Board vision progress is not loaded");
  return { progress, today, answer, flush };
}
