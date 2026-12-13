import { m } from "motion/react";
import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type ReactElement,
} from "react";
import { EASE } from "./motion";
import { useReducedMotion } from "./useReducedMotion";

const EDGE = 8;
const GAP = 8;
const FADE_SECONDS = 0.16;
const CLOSED = { opacity: 0, y: 4 } as const;
const SHOWN = { opacity: 1, y: 0 } as const;
const TIP_CLASS =
  "pointer-events-none fixed z-40 max-w-60 rounded-sm bg-ink px-2.5 py-1.5 text-label whitespace-nowrap text-paper";

function place(anchor: HTMLElement, tip: HTMLElement) {
  const box = anchor.getBoundingClientRect();
  const left = box.left + box.width / 2 - tip.offsetWidth / 2;
  const above = box.top - tip.offsetHeight - GAP;
  tip.style.left = `${Math.max(EDGE, Math.min(innerWidth - tip.offsetWidth - EDGE, left))}px`;
  tip.style.top = `${above < EDGE ? box.bottom + GAP : above}px`;
}

export function useTip(text: string) {
  const id = useId();
  const reduced = useReducedMotion();
  const anchor = useRef<HTMLButtonElement>(null);
  const tip = useRef<HTMLSpanElement>(null);
  const [open, setOpen] = useState(false);

  const show = useCallback(() => setOpen(true), []);
  const hide = useCallback(() => setOpen(false), []);

  useLayoutEffect(() => {
    if (open && anchor.current && tip.current) {
      place(anchor.current, tip.current);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    window.addEventListener("scroll", hide, { passive: true });
    return () => window.removeEventListener("scroll", hide);
  }, [open, hide]);

  const trigger = {
    ref: anchor,
    "aria-describedby": id,
    onPointerEnter: show,
    onPointerLeave: () => {
      if (document.activeElement !== anchor.current) hide();
    },
    onFocus: show,
    onBlur: hide,
    onKeyDown: (event: { key: string }) => {
      if (event.key === "Escape") hide();
    },
  };

  const element: ReactElement = reduced ? (
    <span ref={tip} id={id} role="tooltip" hidden={!open} className={TIP_CLASS}>
      {text}
    </span>
  ) : (
    <m.span
      ref={tip}
      id={id}
      role="tooltip"
      hidden={!open}
      className={TIP_CLASS}
      initial={false}
      animate={open ? SHOWN : CLOSED}
      transition={{ duration: FADE_SECONDS, ease: EASE }}
    >
      {text}
    </m.span>
  );

  return { trigger, tip: element };
}
