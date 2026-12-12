import { useReducer } from "react";
import { FormButton } from "@/components/FormButton";
import { sectionHead } from "@/components/printStyles";
import { StrikeBand } from "@/components/strike/StrikeBand";
import { shapes } from "@/games/Counts";
import { MAX_HINTS, type Puzzle } from "@/lib/puzzles";
import { cn } from "@/lib/utils";
import { Board } from "@/review/Board";
import { severityName } from "@/review/labels";
import { Answer } from "./Answer";
import { answerKey, answerView } from "./answerView";
import { CheckFailure } from "./CheckFailure";
import { MoveEntry } from "./MoveEntry";
import { PiecesList } from "./PiecesList";
import { reduce, START } from "./session";
import { Stage } from "./Stage";
import { Status } from "./Status";
import { useAttempt } from "./useAttempt";
import { useStrike } from "./useStrike";
import { answerLabel, boardLabel, contextText } from "./words";

const HINT_BUTTONS = ["Hint: what went wrong", "Hint: which piece"] as const;
const NO_MORE_HINTS = "No more hints";

function Severity({ severity }: { severity: Puzzle["severity"] }) {
  return (
    <p className="inline-flex items-center gap-1.5 text-sm font-[650] text-destructive">
      <span
        aria-hidden="true"
        className={cn(
          "size-2.5 shrink-0 border-2 border-current",
          shapes[severity],
        )}
      />
      {severityName(severity)}
    </p>
  );
}

export function PuzzleView({
  puzzle,
  index,
  total,
  focus,
  onNext,
  onStale,
}: {
  puzzle: Puzzle;
  index: number;
  total: number;
  focus: boolean;
  onNext: () => void;
  onStale: () => void;
}) {
  const [session, dispatch] = useReducer(reduce, START);
  const strike = useStrike(session);
  const ask = useAttempt(
    puzzle,
    (checked) => {
      dispatch({ type: "checked", checked });
      strike.begin(checked);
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
  const view = ended && answerView(puzzle.fen, ended);
  const label = ended ? answerLabel(ended) : boardLabel(puzzle);

  return (
    <div className="grid gap-4">
      <Stage focus={focus} className={sectionHead}>
        {`Puzzle ${index + 1} of ${total}`}
      </Stage>
      <div className="grid justify-items-start gap-2">
        <Severity severity={puzzle.severity} />
        <p className="max-w-[65ch]">{contextText(puzzle)}</p>
      </div>
      <div className="grid items-start gap-4 md:grid-cols-2 md:gap-x-6">
        <div className="min-w-0 md:col-start-1 md:row-start-1">
          {view ? (
            <Board
              view={view}
              label={`Chess board. ${label}`}
              caption={label}
              orientation={puzzle.your_color}
              keyRows={answerKey(view)}
              overlay={
                strike.banded && strike.words ? (
                  <StrikeBand word={strike.words.band} onDone={strike.end} />
                ) : undefined
              }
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
        <div className="grid min-w-0 gap-4 md:col-start-2 md:row-span-2 md:row-start-1">
          <Status
            puzzle={puzzle}
            session={session}
            checking={ask.isPending && ask.variables?.move !== null}
            held={strike.banded}
          />
          {ask.error && <CheckFailure error={ask.error} />}
          {ended && session.last ? (
            <Answer
              gameId={puzzle.game_id}
              fen={puzzle.fen}
              answer={ended}
              before={session.last.chance_before}
              sticker={strike.words?.sticker ?? null}
              holdScroll={strike.banded}
              onNext={onNext}
            />
          ) : (
            <div className="flex flex-wrap gap-3">
              <FormButton
                variant="outline"
                disabled={session.hints >= MAX_HINTS}
                onClick={() => dispatch({ type: "hint" })}
              >
                {HINT_BUTTONS[session.hints] ?? NO_MORE_HINTS}
              </FormButton>
              <FormButton
                variant="outline"
                disabled={ask.isPending}
                busy={ask.isPending && ask.variables?.move === null}
                onClick={() => send(null)}
              >
                Show the answer
              </FormButton>
            </div>
          )}
        </div>
        <div className="min-w-0 md:col-start-1 md:row-start-2">
          <PiecesList fen={puzzle.fen} />
        </div>
      </div>
    </div>
  );
}
