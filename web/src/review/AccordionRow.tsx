import { AnimatePresence, m } from "motion/react";
import { useId, type ReactNode } from "react";
import { Mono } from "@/components/Mono";
import { cn, focusRing } from "@/lib/utils";
import { CLOSE_SECONDS, EASE, OPEN_SECONDS } from "./motion";
import { useReducedMotion } from "./useReducedMotion";

const SHUT = { height: 0, opacity: 0 } as const;
const OPENED = { height: "auto", opacity: 1 } as const;

function Region({
  open,
  id,
  labelledBy,
  children,
}: {
  open: boolean;
  id: string;
  labelledBy: string;
  children: ReactNode;
}) {
  const reduced = useReducedMotion();
  const body = <div className="px-1.5 pt-1 pb-4">{children}</div>;

  if (reduced) {
    return open ? (
      <div
        id={id}
        role="region"
        aria-labelledby={labelledBy}
        className="-mx-1.5"
      >
        {body}
      </div>
    ) : null;
  }
  return (
    <AnimatePresence initial={false}>
      {open && (
        <m.div
          key={id}
          id={id}
          role="region"
          aria-labelledby={labelledBy}
          className="-mx-1.5 overflow-hidden"
          initial={SHUT}
          animate={{
            ...OPENED,
            transition: { duration: OPEN_SECONDS, ease: EASE },
          }}
          exit={{
            ...SHUT,
            transition: { duration: CLOSE_SECONDS, ease: EASE },
          }}
        >
          {body}
        </m.div>
      )}
    </AnimatePresence>
  );
}

export function AccordionRow({
  label,
  move,
  swing,
  open,
  onToggle,
  children,
}: {
  label: ReactNode;
  move: string;
  swing: string;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
}) {
  const id = useId();
  const triggerId = `${id}-trigger`;
  const regionId = `${id}-region`;

  return (
    <li className="@container border-b border-line">
      <h3>
        <button
          type="button"
          id={triggerId}
          aria-expanded={open}
          aria-controls={regionId}
          onClick={onToggle}
          className={cn(
            "group grid min-h-14 w-full grid-cols-[minmax(0,1fr)_auto_20px] items-center gap-x-4 gap-y-0.5 rounded-sm py-2 text-left font-medium @min-[24rem]:grid-cols-[minmax(0,1fr)_auto_auto_20px]",
            focusRing,
          )}
        >
          <span className="col-start-1 row-start-1">{label}</span>
          <Mono className="col-start-2 row-start-1 row-span-2 text-[0.9375rem] group-hover:underline underline-offset-4 @min-[24rem]:col-start-2 @min-[24rem]:row-span-1">
            {move}
          </Mono>
          <Mono className="col-start-1 row-start-2 text-small font-normal text-muted @min-[24rem]:col-start-3 @min-[24rem]:row-start-1">
            {swing}
          </Mono>
          <Mono
            aria-hidden="true"
            className="col-start-3 row-start-1 row-span-2 justify-self-end text-xl leading-none font-normal text-muted @min-[24rem]:col-start-4 @min-[24rem]:row-span-1"
          >
            {open ? "−" : "+"}
          </Mono>
        </button>
      </h3>
      <Region open={open} id={regionId} labelledBy={triggerId}>
        {children}
      </Region>
    </li>
  );
}
