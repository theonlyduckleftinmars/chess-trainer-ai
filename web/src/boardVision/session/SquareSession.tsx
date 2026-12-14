import {
  useLayoutEffect,
  useMemo,
  useRef,
  type FocusEvent,
  type ReactNode,
} from "react";
import { mono } from "@/components/Mono";
import { APP_NAME } from "@/lib/appName";
import { cn } from "@/lib/utils";
import { SESSION_SIZE, stepOf } from "../mastery";
import { choicesFor } from "./choices";
import { cleanName, NameChoices, NameTyping } from "./NameAnswer";
import { isMixed, type SquareSessionId } from "./queues";
import { titleOf } from "./result";
import { SessionBoard, type Marks } from "./SessionBoard";
import { SessionFrame } from "./SessionFrame";
import { SessionHud } from "./SessionHud";
import { useSquareSession } from "./useSquareSession";
import { usePicking } from "./usePicking";

const ANSWER_CONTROL =
  "button[data-square][tabindex='0'], input[data-name-input], button[data-choice]";
const FIND_LABEL =
  "Board seen from {side}'s side, no coordinates. Arrow keys move between squares, Enter picks.";
const NAME_LABEL = "Board with one square marked. Its name is not read out.";
const NOTES = {
  find: "Tap the square. Arrow keys and Enter work too.",
  type: "Type the letter, then the number.",
  pick: "Pick its name below.",
};

function headingOf(session: SquareSessionId) {
  if (session === "check") return "2-minute check";
  if (session === "mix") return "Practice";
  return stepOf(session).title;
}

function marksFor(
  mode: "find" | "name",
  item: string,
  miss: { picked: string } | null,
  blink: string | null,
): Marks {
  if (mode === "name") return { [item]: miss ? "flash" : "target" };
  if (miss) return { [miss.picked]: "wrong", [item]: "flash" };
  return blink ? { [blink]: "right" } : {};
}

export function SquareSession({ session }: { session: SquareSessionId }) {
  const run = useSquareSession(session);
  const { state, submit } = run;
  const picking = usePicking();
  const root = useRef<HTMLDivElement>(null);
  const inAnswer = useRef(false);
  const shown = state.queue[Math.min(state.index, state.queue.length - 1)]!;
  const step = stepOf(shown.step);
  const mode = step.mode === "name" ? "name" : "find";
  const side = step.side ?? "white";
  const mixed = isMixed(session);
  const choices = useMemo(() => choicesFor(shown.item), [state.index]);
  const lastMode = useRef(mode);

  useLayoutEffect(() => {
    if (lastMode.current === mode) return;
    lastMode.current = mode;
    const dropped =
      !document.activeElement || document.activeElement === document.body;
    if (inAnswer.current && dropped) {
      root.current?.querySelector<HTMLElement>(ANSWER_CONTROL)?.focus();
    }
  }, [mode]);

  const track = {
    onFocus: () => {
      inAnswer.current = true;
    },
    onBlur: (event: FocusEvent<HTMLElement>) => {
      const next = event.relatedTarget;
      if (next instanceof Node && !event.currentTarget.contains(next)) {
        inAnswer.current = false;
      }
    },
  };

  function type(raw: string) {
    const clean = cleanName(raw);
    run.type(clean);
    if (clean.length === 2) submit(clean);
  }

  const label = mode === "find" ? "Find" : "Name the marked square";
  let prompt: ReactNode = null;
  if (mode === "find") {
    prompt = (
      <p
        data-testid="prompt"
        className={cn(
          mono,
          "mt-1.5 text-[6rem] leading-none font-medium tracking-[-0.05em] max-sm:mt-0.5 max-sm:text-[3.75rem]",
        )}
      >
        {shown.item}
      </p>
    );
  } else if (!picking) {
    prompt = (
      <div {...track}>
        <NameTyping
          typed={state.typed}
          missed={state.miss !== null}
          onType={type}
        />
      </div>
    );
  }

  const board = (
    <div {...track}>
      <SessionBoard
        side={side}
        label={
          mode === "find"
            ? FIND_LABEL.replace("{side}", side === "white" ? "White" : "Black")
            : NAME_LABEL
        }
        marks={marksFor(mode, shown.item, state.miss, state.blink)}
        onPick={mode === "find" ? submit : undefined}
      />
      {mode === "name" && picking && (
        <NameChoices
          choices={choices}
          answer={shown.item}
          picked={state.miss?.picked ?? null}
          onPick={submit}
        />
      )}
      <p className="mt-3 text-small text-muted">
        {mode === "find" ? NOTES.find : picking ? NOTES.pick : NOTES.type}
      </p>
    </div>
  );

  return (
    <SessionFrame
      ref={root}
      title={headingOf(session)}
      documentTitle={`${titleOf(session)} | ${APP_NAME}`}
      meta={`${mixed ? "Squares from both sides" : step.sub}. ${SESSION_SIZE} prompts, no clock.`}
      hud={
        <SessionHud
          label={mixed ? `${label}, ${step.sub}` : label}
          at={state.index}
          total={state.queue.length}
          feedback={state.feedback}
          say={state.say}
        >
          {prompt}
        </SessionHud>
      }
      board={board}
      onEnd={run.end}
    />
  );
}
