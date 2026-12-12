import { Link } from "@tanstack/react-router";
import { useMemo } from "react";
import { FormButton } from "@/components/FormButton";
import { rowLink } from "@/components/printStyles";
import { Sticker } from "@/components/strike/Sticker";
import type { PuzzleAnswer } from "@/lib/puzzles";
import { HumanLine } from "@/review/HumanLine";
import { panel } from "@/review/styles";
import { analyse } from "./moves";
import { Stage } from "./Stage";
import { chancesText } from "./words";

export function Answer({
  gameId,
  fen,
  answer,
  before,
  sticker,
  onNext,
}: {
  gameId: string;
  fen: string;
  answer: PuzzleAnswer;
  before: number;
  sticker: string | null;
  onNext: () => void;
}) {
  const { candidates } = useMemo(() => analyse(fen), [fen]);
  const say = (uci: string, san: string) =>
    candidates.find((c) => c.uci === uci)?.text ?? san;

  return (
    <section aria-labelledby="puzzle-answer" className={`${panel} grid gap-3`}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Stage focus level="h3" id="puzzle-answer">
          The answer
        </Stage>
        {sticker && <Sticker word={sticker} />}
      </div>
      <p>
        <strong className="font-extrabold">The better move:</strong>{" "}
        {say(answer.best_move, answer.best_san)}.
      </p>
      <p>
        <strong className="font-extrabold">In the game you played:</strong>{" "}
        {say(answer.game_move, answer.game_san)}.{" "}
        {chancesText(before, answer.game_chance_after)}
      </p>
      <p>{answer.explanation}</p>
      <HumanLine moves={answer.human_moves} rating={answer.human_rating} />
      <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
        <FormButton
          className="focus-visible:ring-offset-paper"
          onClick={onNext}
        >
          Next puzzle
        </FormButton>
        <Link to="/games/$gameId" params={{ gameId }} className={rowLink}>
          Open this game
        </Link>
      </div>
    </section>
  );
}
