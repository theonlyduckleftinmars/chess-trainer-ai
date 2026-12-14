import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useReducer, useRef } from "react";
import { stepOf } from "../mastery";
import { useBoardVisionProgress } from "../useBoardVisionProgress";
import { missedFeedback, rightFeedback } from "./feedback";
import { isMixed, startQueue, type SquareSessionId } from "./queues";
import { buildResult, RESULT_KEY } from "./result";
import {
  isFinished,
  promptOf,
  sessionReducer,
  startSession,
} from "./sessionState";

export const FLASH_MS = 600;
export const BLINK_MS = 260;

export function useSquareSession(session: SquareSessionId) {
  const { progress, today, answer, scheduleCheck } = useBoardVisionProgress();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [state, dispatch] = useReducer(sessionReducer, undefined, () =>
    startSession(session, startQueue(session, progress, today), progress),
  );
  const ended = useRef(false);
  const shownAt = useRef(0);
  const prompt = promptOf(state);
  const over = isFinished(state);

  useEffect(() => {
    shownAt.current = performance.now();
  }, [state.index]);

  useEffect(() => {
    if (!state.miss) return;
    const timer = setTimeout(() => dispatch({ type: "advance" }), FLASH_MS);
    return () => clearTimeout(timer);
  }, [state.miss]);

  useEffect(() => {
    if (state.blink === null) return;
    const timer = setTimeout(() => dispatch({ type: "unblink" }), BLINK_MS);
    return () => clearTimeout(timer);
  }, [state.blink]);

  function finish(early: boolean) {
    if (ended.current) return;
    ended.current = true;
    queryClient.setQueryData(
      RESULT_KEY,
      buildResult({
        session,
        early,
        right: state.right,
        answered: state.answered,
        touched: state.touched,
        missed: state.missed,
        start: state.start,
        final: state.latest,
        today,
      }),
    );
    if (session === "check") scheduleCheck();
    void navigate({ to: "/board-vision/done" });
  }

  useEffect(() => {
    if (over) finish(false);
  });

  function submit(picked: string) {
    if (!prompt || state.miss || ended.current) return;
    const ms = performance.now() - shownAt.current;
    const ok = picked === prompt.item;
    const from = state.latest.steps[prompt.step][prompt.item]?.state ?? "new";
    const progressAfter = answer(prompt.step, prompt.item, ok, ms);
    const after = progressAfter ?? state.latest;
    if (ok) {
      const to = after.steps[prompt.step][prompt.item]?.state ?? from;
      dispatch({
        type: "right",
        picked,
        progress: after,
        feedback: rightFeedback(ms, from, to, prompt.item),
      });
      return;
    }
    dispatch({
      type: "missed",
      picked,
      progress: after,
      feedback: missedFeedback(prompt.item, !isMixed(session)),
    });
  }

  return {
    state,
    prompt,
    step: prompt ? stepOf(prompt.step) : null,
    submit,
    type: (value: string) => dispatch({ type: "typed", value }),
    end: () => finish(true),
  };
}
