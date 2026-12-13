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
const GRACE_MS = 150;
const CLOSED = { opacity: 0, y: 4 } as const;
const SHOWN = { opacity: 1, y: 0 } as const;
const TIP_CLASS =
  "fixed z-40 max-w-60 rounded-sm bg-ink px-2.5 py-1.5 text-label whitespace-nowrap text-paper";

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

  const grace = useRef<number>(undefined);

  const stopGrace = useCallback(() => window.clearTimeout(grace.current), []);
  const show = useCallback(() => {
    stopGrace();
    setOpen(true);
  }, [stopGrace]);
  const hide = useCallback(() => {
    stopGrace();
    setOpen(false);
  }, [stopGrace]);
  const hideSoon = useCallback(() => {
    stopGrace();
    grace.current = window.setTimeout(() => {
      if (document.activeElement !== anchor.current) setOpen(false);
    }, GRACE_MS);
  }, [stopGrace]);

  useLayoutEffect(() => {
    if (open && anchor.current && tip.current) {
      place(anchor.current, tip.current);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const follow = () => {
      if (anchor.current && tip.current) place(anchor.current, tip.current);
    };
    const dismiss = (event: KeyboardEvent) => {
      if (event.key === "Escape") hide();
    };
    window.addEventListener("scroll", follow, { passive: true });
    window.addEventListener("resize", follow);
    document.addEventListener("keydown", dismiss);
    return () => {
      window.removeEventListener("scroll", follow);
      window.removeEventListener("resize", follow);
      document.removeEventListener("keydown", dismiss);
    };
  }, [open, hide]);

  useEffect(() => stopGrace, [stopGrace]);

  const trigger = {
    ref: anchor,
    "aria-describedby": id,
    onPointerEnter: show,
    onPointerLeave: hideSoon,
    onFocus: show,
    onBlur: hide,
  };
  const hover = { onPointerEnter: show, onPointerLeave: hideSoon };

  const element: ReactElement = reduced ? (
    <span
      ref={tip}
      id={id}
      role="tooltip"
      hidden={!open}
      className={TIP_CLASS}
      {...hover}
    >
      {text}
    </span>
  ) : (
    <m.span
      ref={tip}
      id={id}
      role="tooltip"
      hidden={!open}
      className={TIP_CLASS}
      {...hover}
      initial={false}
      animate={open ? SHOWN : CLOSED}
      transition={{ duration: FADE_SECONDS, ease: EASE }}
    >
      {text}
    </m.span>
  );

  return { trigger, tip: element };
}
