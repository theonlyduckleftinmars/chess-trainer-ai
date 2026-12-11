import { useEffect, useRef, useState, type PointerEvent } from "react";

const DRAG_START_PX = 4;
const CELLS = 8;

export type Drag = {
  pieces: ReadonlyMap<string, string>;
  onLift: (square: string) => void;
  onDrop: (from: string, to: string | null) => void;
};

type Press = {
  id: number;
  from: string;
  piece: string;
  x: number;
  y: number;
  lifted: boolean;
};

const clamp = (value: number, max: number) => Math.min(Math.max(value, 0), max);

function cellsAt(event: PointerEvent<HTMLElement>) {
  const box = event.currentTarget.getBoundingClientRect();
  return {
    box,
    col: ((event.clientX - box.left) / box.width) * CELLS,
    row: ((event.clientY - box.top) / box.height) * CELLS,
  };
}

function coveredAt(event: PointerEvent<HTMLElement>) {
  const top = document.elementFromPoint(event.clientX, event.clientY);
  return !top || !event.currentTarget.contains(top);
}

function centredOn(event: PointerEvent<HTMLElement>) {
  const { box, col, row } = cellsAt(event);
  const place = (cell: number, side: number) =>
    clamp((cell - 0.5) * (side / CELLS), side - side / CELLS);
  return `translate(${place(col, box.width)}px, ${place(row, box.height)}px)`;
}

export function useDragGesture(
  drag: Drag | undefined,
  files: readonly string[],
  ranks: readonly string[],
) {
  const press = useRef<Press | null>(null);
  const dragged = useRef(false);
  const copy = useRef<HTMLDivElement>(null);
  const [held, setHeld] = useState<{ piece: string; at: string } | null>(null);
  const holding = held !== null;

  function squareAt(event: PointerEvent<HTMLElement>) {
    const { col, row } = cellsAt(event);
    const file = files[Math.floor(col)];
    const rank = ranks[Math.floor(row)];
    return file && rank ? file + rank : null;
  }

  function end(to: string | null) {
    const done = press.current;
    press.current = null;
    if (!done?.lifted) return;
    dragged.current = true;
    setHeld(null);
    drag?.onDrop(done.from, to);
  }

  useEffect(() => {
    if (!holding) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") end(null);
    };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  });

  function onPointerDown(event: PointerEvent<HTMLElement>) {
    dragged.current = false;
    if (!event.isPrimary || event.button !== 0) return;
    const from = squareAt(event);
    const piece = from && drag?.pieces.get(from);
    press.current =
      from && piece
        ? {
            id: event.pointerId,
            from,
            piece,
            x: event.clientX,
            y: event.clientY,
            lifted: false,
          }
        : null;
  }

  function onPointerMove(event: PointerEvent<HTMLElement>) {
    const current = press.current;
    if (!current || current.id !== event.pointerId) return;
    if (current.lifted) {
      if (copy.current) copy.current.style.transform = centredOn(event);
      return;
    }
    const moved = Math.hypot(
      event.clientX - current.x,
      event.clientY - current.y,
    );
    if (moved < DRAG_START_PX) return;
    press.current = { ...current, lifted: true };
    event.currentTarget.setPointerCapture(event.pointerId);
    drag?.onLift(current.from);
    setHeld({ piece: current.piece, at: centredOn(event) });
  }

  const finish = (event: PointerEvent<HTMLElement>, to: string | null) => {
    if (press.current?.id === event.pointerId) end(to);
  };

  return {
    held,
    copy,
    wasDragged: () => dragged.current,
    handlers: {
      onPointerDown,
      onPointerMove,
      onPointerUp: (event: PointerEvent<HTMLElement>) =>
        finish(event, coveredAt(event) ? null : squareAt(event)),
      onPointerCancel: (event: PointerEvent<HTMLElement>) =>
        finish(event, null),
      onLostPointerCapture: (event: PointerEvent<HTMLElement>) => {
        if (event.target === event.currentTarget) finish(event, null);
      },
    },
  };
}
