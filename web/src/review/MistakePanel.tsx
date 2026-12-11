import { ChevronLeft, ChevronRight, type LucideIcon } from "lucide-react";
import { useId } from "react";
import { FormButton } from "@/components/FormButton";
import { sectionTitle } from "@/components/printStyles";
import type { FlaggedMove } from "@/lib/endpoints";
import type { Severity } from "@/lib/vocab";
import { cn } from "@/lib/utils";
import { Explain } from "./Explain";
import { HumanLine } from "./HumanLine";
import {
  chancesText,
  mistakeTitle,
  severityMark,
  severityName,
} from "./labels";
import {
  currentMistake,
  nextMistake,
  previousMistake,
  type Replay,
} from "./position";
import { ICON_STROKE, iconButton, panel } from "./styles";

const SHAPES: Record<Severity, string> = {
  inaccuracy: "rounded-full",
  mistake: "rounded-full bg-current",
  blunder: "rotate-45 scale-90 rounded-[1px] bg-current",
};

function Pager({
  icon: Glyph,
  label,
  to,
  onSelect,
}: {
  icon: LucideIcon;
  label: string;
  to: number | undefined;
  onSelect: (position: number) => void;
}) {
  return (
    <FormButton
      variant="outline"
      className={iconButton}
      aria-label={label}
      disabled={to === undefined}
      onClick={() => to !== undefined && onSelect(to)}
    >
      <Glyph aria-hidden="true" className="size-5" strokeWidth={ICON_STROKE} />
    </FormButton>
  );
}

function Entry({
  gameId,
  explainable,
  mistake,
  replayed,
  rating,
}: {
  gameId: string;
  explainable: boolean;
  mistake: FlaggedMove;
  replayed: Replay;
  rating: number | null;
}) {
  return (
    <div className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-x-3 sm:grid-cols-[3.5rem_minmax(0,1fr)]">
      <p
        aria-hidden="true"
        className="text-center text-[2.75rem] leading-[0.9] font-extrabold tracking-[-0.02em] text-destructive font-stretch-[68%] sm:text-[3.5rem]"
      >
        {severityMark[mistake.severity]}
      </p>
      <div className="grid gap-3">
        <p className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <span className="text-[1.375rem] leading-[1.25] font-bold">
            {mistakeTitle(mistake, replayed)}
          </span>
          <span className="inline-flex items-center gap-1.5 text-sm font-[650] text-destructive">
            <span
              aria-hidden="true"
              className={cn(
                "size-2.5 shrink-0 border-2 border-current",
                SHAPES[mistake.severity],
              )}
            />
            {severityName(mistake.severity)}
          </span>
        </p>
        <p>{mistake.explanation}</p>
        <Explain
          key={mistake.half_move}
          gameId={gameId}
          mistake={mistake}
          available={explainable}
        />
        <HumanLine moves={mistake.human_moves} rating={rating} />
        <p className="text-sm text-muted-foreground">{chancesText(mistake)}</p>
      </div>
    </div>
  );
}

export function MistakePanel({
  gameId,
  explainable,
  mistakes,
  replayed,
  position,
  rating,
  onSelect,
}: {
  gameId: string;
  explainable: boolean;
  mistakes: readonly FlaggedMove[];
  replayed: Replay;
  position: number;
  rating: number | null;
  onSelect: (position: number) => void;
}) {
  const index = currentMistake(mistakes, position);
  const mistake = mistakes[index];
  const headingId = useId();

  return (
    <section
      aria-labelledby={headingId}
      className={cn(panel, "grid content-start gap-4")}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={headingId} className={sectionTitle}>
          Your mistakes ({mistakes.length})
        </h2>
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Pager
            icon={ChevronLeft}
            label="Previous mistake"
            to={previousMistake(mistakes, position)}
            onSelect={onSelect}
          />
          <span>
            {index + 1} of {mistakes.length}
          </span>
          <Pager
            icon={ChevronRight}
            label="Next mistake"
            to={nextMistake(mistakes, position)}
            onSelect={onSelect}
          />
        </div>
      </div>
      {mistake ? (
        <Entry
          gameId={gameId}
          explainable={explainable}
          mistake={mistake}
          replayed={replayed}
          rating={rating}
        />
      ) : (
        <p>Use the arrows to see your mistakes.</p>
      )}
    </section>
  );
}
