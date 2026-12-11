import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ErrorLine } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { SelectField } from "@/components/SelectField";
import { cn } from "@/lib/utils";
import { setMoveList, useMoveList } from "@/lib/useMoveList";
import { Board } from "@/review/Board";
import { ListControl } from "./ListControl";
import {
  afterMove,
  analyse,
  marksFor,
  targetMove,
  withoutPiece,
  type Candidate,
} from "./moves";

const NO_CHOICE = "";
const NO_KEY: readonly never[] = [];
const NO_PIECES: ReadonlyMap<string, string> = new Map();

type Props = {
  fen: string;
  orientation: "white" | "black";
  label: string;
  caption: string;
  hint?: string | null;
  pending?: boolean;
  onMove: (uci: string) => void;
};

function Entry({
  fen,
  orientation,
  label,
  caption,
  hint = null,
  pending = false,
  onMove,
}: Props) {
  const { candidates, own } = useMemo(() => analyse(fen), [fen]);
  const [picked, setPicked] = useState<string | null>(null);
  const [lifted, setLifted] = useState<string | null>(null);
  const [sent, setSent] = useState<Candidate | null>(null);
  const [wasPending, setWasPending] = useState(pending);
  const [choice, setChoice] = useState(NO_CHOICE);
  const [missing, setMissing] = useState(false);
  const [asked, setAsked] = useState(false);
  const [listed] = useMoveList();
  const select = useRef<HTMLSelectElement>(null);

  if (pending !== wasPending) {
    setWasPending(pending);
    if (!pending) setSent(null);
  }

  useEffect(() => {
    if (asked) select.current?.focus();
  }, [asked]);

  const shown = lifted
    ? withoutPiece(fen, lifted)
    : pending && sent
      ? afterMove(fen, sent)
      : fen;

  function send(move: Candidate) {
    setPicked(null);
    setLifted(null);
    setSent(move);
    setChoice(NO_CHOICE);
    setMissing(false);
    onMove(move.uci);
  }

  function tap(square: string) {
    if (pending) return;
    const move = picked && targetMove(candidates, picked, square);
    if (move) return send(move);
    setPicked(own.has(square) && square !== picked ? square : null);
  }

  function lift(square: string) {
    setLifted(square);
    setPicked(square);
  }

  function drop(from: string, to: string | null) {
    const move = to && !pending ? targetMove(candidates, from, to) : undefined;
    if (move) return send(move);
    setLifted(null);
    setPicked(null);
  }

  function play(event: FormEvent) {
    event.preventDefault();
    select.current?.focus();
    if (pending) return;
    const move = candidates.find((c) => c.uci === choice);
    if (move) send(move);
    else setMissing(true);
  }

  return (
    <div className="@container grid gap-4">
      <Board
        view={{ fen: shown, played: null, better: null, human: null }}
        label={label}
        caption={caption}
        orientation={orientation}
        keyRows={NO_KEY}
        animated={false}
        onSquare={tap}
        drag={{
          pieces: pending ? NO_PIECES : own,
          onLift: lift,
          onDrop: drop,
        }}
        marks={marksFor(candidates, picked, hint)}
      />
      <div>
        <p className={cn("text-sm", listed && "mb-3")}>
          Drag your piece to its square.
        </p>
        {listed ? (
          <form
            onSubmit={play}
            className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end"
          >
            <SelectField
              ref={select}
              label="Your move"
              value={choice}
              onChange={(event) => {
                setChoice(event.target.value);
                setMissing(false);
              }}
              options={[
                { value: NO_CHOICE, label: "Choose a move" },
                ...candidates.map((c) => ({ value: c.uci, label: c.text })),
              ]}
            />
            <FormButton type="submit" busy={pending} className="max-sm:w-full">
              Play
            </FormButton>
            {missing && (
              <div className="sm:col-span-2">
                <ErrorLine>Choose a move first.</ErrorLine>
              </div>
            )}
          </form>
        ) : (
          <ListControl
            onShow={() => {
              setAsked(true);
              setMoveList(true);
            }}
          />
        )}
      </div>
    </div>
  );
}

export function MoveEntry(props: Props) {
  return <Entry key={props.fen} {...props} />;
}
