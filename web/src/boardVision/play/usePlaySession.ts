import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useMemo, useReducer, useRef } from "react";
import { kindOf } from "../mastery";
import { RESULT_KEY } from "../session/result";
import { useBoardVisionProgress } from "../useBoardVisionProgress";
import { pickLine, sideOfLine } from "./pickLine";
import { playMissed, playRight } from "./playFeedback";
import { buildPlayResult } from "./playResult";
import { playReducer, startPlay, type PlayState } from "./playState";
import { framesOf, ownsPiece } from "./position";

export const MISS_MS = 1300;
export const REPLY_MS = 420;
export const FIRST_REPLY_MS = 630;
export const NEXT_LINE_MS = 900;
export const CLOSE_MS = 500;

function delayOf({ phase, ply }: PlayState) {
  if (phase === "miss") return MISS_MS;
  if (phase === "reply") return ply === 0 ? FIRST_REPLY_MS : REPLY_MS;
  if (phase === "next") return NEXT_LINE_MS;
  if (phase === "closing") return CLOSE_MS;
  return null;
}

export function usePlaySession() {
  const { progress, today, answer, flush } = useBoardVisionProgress();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [state, dispatch] = useReducer(playReducer, undefined, () =>
    startPlay(pickLine(progress, today, "white", []), progress),
  );
  const frames = useMemo(() => framesOf(state.line), [state.line]);
  const ended = useRef(false);
  const shownAt = useRef(0);

  useEffect(() => {
    if (state.phase === "user") shownAt.current = performance.now();
  }, [state.phase, state.ply, state.lineNo]);

  useEffect(() => flush, [flush]);

  function finish(early: boolean) {
    if (ended.current) return;
    ended.current = true;
    queryClient.setQueryData(
      RESULT_KEY,
      buildPlayResult({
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
    flush();
    void navigate({ to: "/board-vision/done" });
  }

  useEffect(() => {
    const delay = delayOf(state);
    if (delay === null) return;
    const timer = setTimeout(() => {
      if (state.phase === "closing") return finish(false);
      if (state.phase !== "next") return dispatch({ type: "tick" });
      const side = sideOfLine(state.lineNo + 1);
      const line = pickLine(state.latest, today, side, state.used);
      dispatch({ type: "line", line });
    }, delay);
    return () => clearTimeout(timer);
  }, [state.phase, state.ply, state.lineNo]);

  function pick(square: string) {
    if (state.phase !== "user" || ended.current) return;
    if (ownsPiece(frames[state.ply]![square], state.side)) {
      dispatch({ type: "select", square });
      return;
    }
    const from = state.selected;
    if (!from) return;
    const move = state.line.moves[state.ply]!;
    const kind = kindOf(move.san);
    const ms = performance.now() - shownAt.current;
    const ok = from === move.from && square === move.to;
    const before = state.latest.steps.play[kind]?.state ?? "new";
    const progressAfter = answer("play", kind, ok, ms) ?? state.latest;
    if (ok) {
      const to = progressAfter.steps.play[kind]?.state ?? before;
      dispatch({
        type: "right",
        kind,
        progress: progressAfter,
        feedback: playRight(ms, before, to, kind),
      });
      return;
    }
    dispatch({
      type: "missed",
      kind,
      tried: { from, to: square },
      progress: progressAfter,
      feedback: playMissed(move.san),
    });
  }

  return {
    state,
    frame: frames[state.ply]!,
    pick,
    end: () => finish(true),
  };
}
