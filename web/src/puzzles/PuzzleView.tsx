import { Eye, Lightbulb } from "lucide-react";
import { useReducer } from "react";
import { FormButton } from "@/components/FormButton";
import { MAX_HINTS, type Puzzle } from "@/lib/puzzles";
import { Board } from "@/review/Board";
import { Answer } from "./Answer";
import { answerKey, answerView } from "./answerView";
import { CheckFailure } from "./CheckFailure";
import { MoveEntry } from "./MoveEntry";
import { PiecesList } from "./PiecesList";
import { FadeIn } from "./motion";
import { reduce, START } from "./session";
import { Status } from "./Status";
import { TaskCard } from "./TaskCard";
import { useAttempt } from "./useAttempt";
import { answerLabel, boardLabel } from "./words";

const HINT_BUTTONS = ["Hint: what went wrong", "Hint: which piece"] as const;
const NO_MORE_HINTS = "No more hints";
const SHOW_ANSWER = "Show the answer";

export function PuzzleView({
  puzzle,
  fade,
  onNext,
  onSolved,
  onStale,
}: {
  puzzle: Puzzle;
  fade: boolean;
  onNext: () => void;
  onSolved: () => void;
  onStale: () => void;
}) {
  const [session, dispatch] = useReducer(reduce, START);
  const ask = useAttempt(
    puzzle,
    (checked, attempt) => {
      dispatch({ type: "checked", checked, move: attempt.move });
      if (checked.result === "solved") onSolved();
    },
    onStale,
  );
  const { ended } = session;
  const send = (move: string | null) =>
    ask.mutate({
      move,
      wrongTries: session.wrongTries,
      hints: session.hints,
    });
  const view = ended && answerView(puzzle.fen, ended, puzzle.severity);
  const label = ended ? answerLabel(ended) : boardLabel(puzzle);

  return (
    <div className="grid items-start gap-3 lg:grid-cols-[minmax(0,35rem)_minmax(0,1fr)] lg:grid-rows-[auto_1fr_auto] lg:gap-x-12 lg:gap-y-6">
      <FadeIn show={fade} className="min-w-0 lg:col-start-2 lg:row-start-1">
        <TaskCard puzzle={puzzle} />
      </FadeIn>
      <div className="min-w-0 max-w-[35rem] lg:col-start-1 lg:row-span-2 lg:row-start-1">
        {view ? (
          <Board
            view={view}
            label={`Chess board. ${label}`}
            caption={label}
            orientation={puzzle.your_color}
            keyRows={answerKey(view)}
          />
        ) : (
          <MoveEntry
            fen={puzzle.fen}
            orientation={puzzle.your_color}
            label={`Chess board. ${label}`}
            caption={label}
            hint={session.hints >= MAX_HINTS ? puzzle.hint_square : null}
            pending={ask.isPending}
            onMove={send}
          />
        )}
      </div>
      <div className="min-w-0 lg:col-start-2 lg:row-span-2 lg:row-start-2">
        <Status
          puzzle={puzzle}
          session={session}
          checking={ask.isPending && ask.variables?.move !== null}
        />
        {ask.error && (
          <div className="mb-4">
            <CheckFailure error={ask.error} />
          </div>
        )}
        {ended && session.last ? (
          <Answer
            gameId={puzzle.game_id}
            fen={puzzle.fen}
            answer={ended}
            before={session.last.chance_before}
            onNext={onNext}
          />
        ) : (
          <div className="flex flex-wrap gap-x-4 gap-y-2">
            <FormButton
              variant="outline"
              disabled={session.hints >= MAX_HINTS}
              onClick={() => dispatch({ type: "hint" })}
            >
              <Lightbulb aria-hidden="true" />
              {HINT_BUTTONS[session.hints] ?? NO_MORE_HINTS}
            </FormButton>
            <FormButton
              variant="outline"
              disabled={ask.isPending}
              busy={ask.isPending && ask.variables?.move === null}
              busyLabel={SHOW_ANSWER}
              onClick={() => send(null)}
            >
              <Eye aria-hidden="true" />
              {SHOW_ANSWER}
            </FormButton>
          </div>
        )}
      </div>
      <div className="min-w-0 lg:col-start-1 lg:row-start-3">
        <PiecesList fen={puzzle.fen} />
      </div>
    </div>
  );
}
