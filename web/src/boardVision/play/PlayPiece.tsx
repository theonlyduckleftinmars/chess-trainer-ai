import { useLayoutEffect, useRef } from "react";
import { defaultPieces } from "react-chessboard";
import { EASE } from "@/review/motion";

export const SLIDE_MS = 280;

export type Slide = readonly [x: number, y: number];

export function PlayPiece({ code, slide }: { code: string; slide?: Slide }) {
  const holder = useRef<HTMLSpanElement>(null);
  const Piece = defaultPieces[code]!;

  useLayoutEffect(() => {
    if (!slide) return;
    holder.current?.animate?.(
      [
        { transform: `translate(${slide[0]}%, ${slide[1]}%)` },
        { transform: "none" },
      ],
      { duration: SLIDE_MS, easing: `cubic-bezier(${EASE.join(",")})` },
    );
  }, []);

  return (
    <span ref={holder} className="block size-full">
      <Piece />
    </span>
  );
}
