import {
  ArrowUpDown,
  ChevronFirst,
  ChevronLast,
  ChevronLeft,
  ChevronRight,
  type LucideIcon,
} from "lucide-react";
import { FormButton } from "@/components/FormButton";
import { ICON_STROKE, iconButton } from "./styles";

const GLYPH = 18;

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
    <FormButton
      variant="outline"
      className={iconButton}
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
    >
      <Glyph
        aria-hidden="true"
        size={GLYPH}
        className="size-[18px]"
        strokeWidth={ICON_STROKE}
      />
    </FormButton>
  );
}

export function Controls({
  position,
  last,
  caption,
  onSelect,
  onFlip,
}: {
  position: number;
  last: number;
  caption?: string;
  onSelect: (position: number) => void;
  onFlip: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <div
        role="group"
        aria-label="Step through the moves"
        className="flex gap-2"
      >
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
      </div>
      <FormButton variant="outline" onClick={onFlip}>
        <ArrowUpDown aria-hidden="true" strokeWidth={ICON_STROKE} />
        Flip
      </FormButton>
      {caption && (
        <p aria-hidden="true" className="text-small font-medium">
          {caption}
        </p>
      )}
    </div>
  );
}
