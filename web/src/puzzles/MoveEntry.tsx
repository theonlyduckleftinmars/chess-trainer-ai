import { useMemo, useRef, useState, type FormEvent } from "react";
import { ErrorLine } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { SelectField } from "@/components/SelectField";
import { Board } from "@/review/Board";
import { analyse, marksFor, targetMove, type Candidate } from "./moves";

const NO_CHOICE = "";
const NO_KEY: readonly never[] = [];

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
  const [choice, setChoice] = useState(NO_CHOICE);
  const [missing, setMissing] = useState(false);
  const select = useRef<HTMLSelectElement>(null);

  function send(move: Candidate) {
    setPicked(null);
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

  function play(event: FormEvent) {
    event.preventDefault();
    select.current?.focus();
    if (pending) return;
    const move = candidates.find((c) => c.uci === choice);
    if (move) send(move);
    else setMissing(true);
  }

  return (
    <div className="grid gap-4">
      <Board
        view={{ fen, played: null, better: null, human: null }}
        label={label}
        caption={caption}
        orientation={orientation}
        keyRows={NO_KEY}
        onSquare={tap}
        marks={marksFor(candidates, picked, hint)}
      />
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
    </div>
  );
}

export function MoveEntry(props: Props) {
  return <Entry key={props.fen} {...props} />;
}
