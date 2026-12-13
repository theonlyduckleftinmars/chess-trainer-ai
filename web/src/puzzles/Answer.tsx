import { Link } from "@tanstack/react-router";
import { useMemo } from "react";
import { Card } from "@/components/Card";
import { FormButton } from "@/components/FormButton";
import { Mono } from "@/components/Mono";
import { ArrowGlyph, Button } from "@/components/ui/button";
import type { PuzzleAnswer } from "@/lib/puzzles";
import { HumanLine } from "@/review/HumanLine";
import { analyse } from "./moves";
import { Settle } from "./motion";
import { Stage } from "./Stage";
import { chancesText } from "./words";

const SOLVED_RISE = 8;

export function Answer({
  gameId,
  fen,
  answer,
  before,
  onNext,
}: {
  gameId: string;
  fen: string;
  answer: PuzzleAnswer;
  before: number;
  onNext: () => void;
}) {
  const { candidates } = useMemo(() => analyse(fen), [fen]);
  const say = (uci: string, san: string) =>
    candidates.find((c) => c.uci === uci)?.text ?? san;

  return (
    <Settle rise={SOLVED_RISE}>
      <Card as="section" aria-labelledby="puzzle-answer" className="grid gap-3">
        <Stage
          focus
          level="h3"
          id="puzzle-answer"
          className="text-title lg:text-[1.75rem]"
        >
          The answer
        </Stage>
        <p className="text-muted">
          <strong className="font-semibold">In the game you played:</strong>{" "}
          {say(answer.game_move, answer.game_san)}.{" "}
          {chancesText(before, answer.game_chance_after)}
        </p>
        <p className="rounded-sm bg-ground px-3 py-2">
          <strong className="font-semibold">The better move:</strong>{" "}
          <Mono>{say(answer.best_move, answer.best_san)}</Mono>.
        </p>
        <p>{answer.explanation}</p>
        <HumanLine moves={answer.human_moves} rating={answer.human_rating} />
        <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
          <FormButton onClick={onNext}>
            Next puzzle
            <ArrowGlyph />
          </FormButton>
          <Button asChild variant="secondary">
            <Link to="/games/$gameId" params={{ gameId }}>
              Open this game
              <ArrowGlyph />
            </Link>
          </Button>
        </div>
      </Card>
    </Settle>
  );
}
