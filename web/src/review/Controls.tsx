import {
  ArrowLeft,
  ArrowRight,
  ArrowUpDown,
  ChevronFirst,
  ChevronLast,
  ChevronLeft,
  ChevronRight,
  type LucideIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ICON_STROKE, iconButton, iconWithText, quietButton } from "./styles";

const KBD =
  "inline-grid h-[1.375rem] min-w-6 place-items-center rounded-[3px] border border-input bg-paper px-1.5 text-foreground";

function Step({
  icon: Glyph,
  label,
  disabled,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <Button
      variant="outline"
      size="icon"
      className={cn(quietButton, iconButton)}
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
    >
      <Glyph aria-hidden="true" className="size-5" strokeWidth={ICON_STROKE} />
    </Button>
  );
}

export function Controls({
  position,
  last,
  onSelect,
  onFlip,
}: {
  position: number;
  last: number;
  onSelect: (position: number) => void;
  onFlip: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Step
        icon={ChevronFirst}
        label="Go to the start"
        disabled={position === 0}
        onClick={() => onSelect(0)}
      />
      <Step
        icon={ChevronLeft}
        label="Previous move"
        disabled={position === 0}
        onClick={() => onSelect(position - 1)}
      />
      <Step
        icon={ChevronRight}
        label="Next move"
        disabled={position === last}
        onClick={() => onSelect(position + 1)}
      />
      <Step
        icon={ChevronLast}
        label="Go to the end"
        disabled={position === last}
        onClick={() => onSelect(last)}
      />
      <Button
        variant="outline"
        className={cn(quietButton, iconWithText)}
        onClick={onFlip}
      >
        <ArrowUpDown
          aria-hidden="true"
          className="size-5"
          strokeWidth={ICON_STROKE}
        />
        Flip
      </Button>
      <p
        aria-hidden="true"
        className="ml-auto hidden items-center gap-1 text-xs text-muted-foreground sm:inline-flex"
      >
        <kbd className={KBD}>
          <ArrowLeft
            aria-hidden="true"
            className="size-3.5"
            strokeWidth={ICON_STROKE}
          />
        </kbd>
        <kbd className={KBD}>
          <ArrowRight
            aria-hidden="true"
            className="size-3.5"
            strokeWidth={ICON_STROKE}
          />
        </kbd>
        step through moves
      </p>
    </div>
  );
}
