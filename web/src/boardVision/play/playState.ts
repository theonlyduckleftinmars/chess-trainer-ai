import {
  SESSION_SIZE,
  type KindId,
  type Progress,
  type Side,
} from "../mastery";
import { INTRO, plain, type Feedback } from "../session/feedback";
import type { OpeningLine } from "./lines";
import { isYourPly, sideOfLine } from "./pickLine";

export type Phase = "user" | "miss" | "reply" | "next" | "closing";
export type Attempt = { readonly from: string; readonly to: string };

export type PlayState = {
  readonly line: OpeningLine;
  readonly lineNo: number;
  readonly used: readonly OpeningLine[];
  readonly side: Side;
  readonly ply: number;
  readonly asked: number | null;
  readonly phase: Phase;
  readonly selected: string | null;
  readonly attempt: Attempt | null;
  readonly answered: number;
  readonly right: number;
  readonly start: Progress;
  readonly latest: Progress;
  readonly touched: readonly KindId[];
  readonly missed: readonly string[];
  readonly feedback: Feedback;
  readonly say: string;
};

export type PlayAction =
  | { type: "select"; square: string }
  | { type: "right"; kind: KindId; progress: Progress; feedback: Feedback }
  | {
      type: "missed";
      kind: KindId;
      tried: Attempt;
      progress: Progress;
      feedback: Feedback;
    }
  | { type: "tick" }
  | { type: "line"; line: OpeningLine };

const colour = (side: Side) => (side === "white" ? "White" : "Black");
const opponent = (side: Side): Side => (side === "white" ? "black" : "white");
const withUnique = <T>(list: readonly T[], item: T) =>
  list.includes(item) ? list : [...list, item];

export function opening(line: OpeningLine, lineNo: number) {
  const side = sideOfLine(lineNo);
  const yours = isYourPly(0, side);
  const first = yours
    ? `Play ${line.moves[0]!.san}.`
    : `${colour(opponent(side))} moves first.`;
  return {
    line,
    lineNo,
    side,
    ply: 0,
    asked: yours ? 0 : null,
    phase: yours ? ("user" as const) : ("reply" as const),
    selected: null,
    attempt: null,
    say: `${line.name}, as ${colour(side)}. ${first}`,
  };
}

export function startPlay(line: OpeningLine, progress: Progress): PlayState {
  return {
    ...opening(line, 1),
    used: [line],
    answered: 0,
    right: 0,
    start: progress,
    latest: progress,
    touched: [],
    missed: [],
    feedback: INTRO,
  };
}

export function isOver(state: PlayState) {
  return state.phase === "closing";
}

export function shownCount(state: PlayState) {
  return state.answered - (state.phase === "miss" ? 1 : 0);
}

function afterYours(state: PlayState): PlayState {
  if (state.answered >= SESSION_SIZE) return { ...state, phase: "closing" };
  const finished = state.ply >= state.line.moves.length;
  return { ...state, phase: finished ? "next" : "reply" };
}

function afterTheirs(state: PlayState, played: string): PlayState {
  const move = state.line.moves[state.ply];
  if (!move) return { ...state, phase: "next" };
  const lead = state.ply > 1 ? `${plain(state.feedback)} ` : "";
  return {
    ...state,
    phase: "user",
    asked: state.ply,
    say: `${lead}${colour(opponent(state.side))} plays ${played}. Play ${move.san}.`,
  };
}

export function playReducer(state: PlayState, action: PlayAction): PlayState {
  switch (action.type) {
    case "select":
      if (state.phase !== "user") return state;
      return {
        ...state,
        selected: state.selected === action.square ? null : action.square,
      };
    case "right":
      if (state.phase !== "user") return state;
      return afterYours({
        ...state,
        ply: state.ply + 1,
        answered: state.answered + 1,
        right: state.right + 1,
        selected: null,
        latest: action.progress,
        touched: withUnique(state.touched, action.kind),
        feedback: action.feedback,
        say: plain(action.feedback),
      });
    case "missed":
      if (state.phase !== "user") return state;
      return {
        ...state,
        phase: "miss",
        attempt: action.tried,
        selected: null,
        answered: state.answered + 1,
        latest: action.progress,
        touched: withUnique(state.touched, action.kind),
        missed: withUnique(state.missed, state.line.moves[state.ply]!.san),
        feedback: action.feedback,
        say: plain(action.feedback),
      };
    case "tick": {
      if (state.phase === "miss") {
        return afterYours({ ...state, attempt: null, ply: state.ply + 1 });
      }
      if (state.phase !== "reply") return state;
      const played = state.line.moves[state.ply]!.san;
      return afterTheirs({ ...state, ply: state.ply + 1 }, played);
    }
    case "line":
      if (state.phase !== "next") return state;
      return {
        ...state,
        ...opening(action.line, state.lineNo + 1),
        used: [...state.used, action.line],
      };
  }
}
