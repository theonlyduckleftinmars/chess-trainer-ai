import type { CSSProperties } from "react";

export type Mark = "select" | "target" | "capture" | "hint";
export type Marks = Readonly<Record<string, Mark>>;

const INK = "var(--mark-select)";
const STROKE = "0.25rem";
const ARM = "35%";
const CORNERS = ["top left", "top right", "bottom left", "bottom right"];

const solid = `linear-gradient(${INK}, ${INK})`;
const lone = { backgroundRepeat: "no-repeat" };

export const MARK_STYLES: Record<Mark, CSSProperties> = {
  select: {
    ...lone,
    backgroundImage: CORNERS.flatMap(() => [solid, solid]).join(", "),
    backgroundSize: CORNERS.flatMap(() => [
      `${ARM} ${STROKE}`,
      `${STROKE} ${ARM}`,
    ]).join(", "),
    backgroundPosition: CORNERS.flatMap((corner) => [corner, corner]).join(
      ", ",
    ),
  },
  target: {
    backgroundImage: `radial-gradient(closest-side, ${INK} 0 33%, transparent 35%)`,
  },
  capture: {
    backgroundImage: `radial-gradient(closest-side, transparent 0 74%, ${INK} 76% 94%, transparent 96%)`,
  },
  hint: {
    backgroundImage: `linear-gradient(to bottom left, ${INK} 0 19.5%, transparent 20.5%)`,
  },
};
