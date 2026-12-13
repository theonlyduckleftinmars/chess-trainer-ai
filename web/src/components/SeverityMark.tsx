import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import type { Severity } from "@/lib/vocab";
import { severityMark, severityName } from "@/review/labels";

export const severityShape = {
  inaccuracy: "ring",
  mistake: "disc",
  blunder: "diamond",
} as const satisfies Record<Severity, string>;

export const severityText = {
  inaccuracy: "text-sun-text",
  mistake: "text-orange-text",
  blunder: "text-coral-text",
} as const satisfies Record<Severity, string>;

const SHAPE_CLASS = {
  inaccuracy: "fill-none stroke-sun-ring",
  mistake: "fill-orange",
  blunder: "fill-coral",
} as const satisfies Record<Severity, string>;

const SHAPE_CURRENT = {
  inaccuracy: "fill-none stroke-current",
  mistake: "fill-current",
  blunder: "fill-current",
} as const satisfies Record<Severity, string>;

function Shape({
  severity,
  size,
  inherit,
}: {
  severity: Severity;
  size: number;
  inherit: boolean;
}) {
  const look = (inherit ? SHAPE_CURRENT : SHAPE_CLASS)[severity];
  return (
    <svg
      focusable="false"
      data-shape={severityShape[severity]}
      viewBox="0 0 11 11"
      width={size}
      height={size}
      className={cn("shrink-0", look)}
    >
      {severity === "blunder" && <polygon points="5.5,0 11,5.5 5.5,11 0,5.5" />}
      {severity === "mistake" && <circle cx="5.5" cy="5.5" r="5.5" />}
      {severity === "inaccuracy" && (
        <circle cx="5.5" cy="5.5" r="4.4" strokeWidth="2.2" />
      )}
    </svg>
  );
}

export function SeverityMark({
  severity,
  word = severityName(severity),
  hideWord = false,
  inherit = false,
  dense = false,
  size = 11,
  className,
}: {
  severity: Severity;
  word?: ReactNode;
  hideWord?: boolean;
  inherit?: boolean;
  dense?: boolean;
  size?: number;
  className?: string;
}) {
  return (
    <span
      data-severity={severity}
      className={cn(
        "inline-flex items-center gap-[5px]",
        !dense && "whitespace-nowrap",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className="inline-flex shrink-0 items-center gap-[5px] whitespace-nowrap"
      >
        <Shape severity={severity} size={size} inherit={inherit} />
        <span
          className={cn(
            "font-mono font-medium tracking-[-0.04em]",
            dense && "max-[359px]:hidden",
            !inherit && severityText[severity],
          )}
        >
          {severityMark[severity]}
        </span>
      </span>
      <span className={cn(hideWord && "sr-only")}>
        {hideWord ? <> {word}</> : word}
      </span>
    </span>
  );
}
