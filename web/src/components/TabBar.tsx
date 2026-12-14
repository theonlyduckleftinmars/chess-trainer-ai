import { Link, useLocation, useMatchRoute } from "@tanstack/react-router";
import { Ellipsis } from "lucide-react";
import {
  useEffect,
  useId,
  useRef,
  useState,
  type FocusEvent,
  type ReactNode,
} from "react";
import { m } from "motion/react";
import { useUserId } from "@/auth/session";
import { cn } from "@/lib/utils";
import { CurrentBar } from "./CurrentBar";
import { more, tabs, useIsCurrent } from "./destinations";

const BAR_HEIGHT =
  "h-[calc(var(--tab-bar-height)+env(safe-area-inset-bottom))]";

const onBar = "focus-visible:outline-2 focus-visible:-outline-offset-4";
const tab = cn(
  "focus-visible:outline-2 focus-visible:-outline-offset-3",
  "relative flex min-w-0 flex-col items-center justify-center gap-0.5 px-0.5 font-medium text-muted transition-colors hover:text-ink",
  "aria-[current=page]:text-ink data-[current=true]:text-ink",
);
const panelLink = cn(
  onBar,
  "flex min-h-11 items-center rounded-sm px-3 text-body font-medium text-ink hover:bg-accent",
  "aria-[current=page]:font-semibold",
);
const currentBar = "inset-x-[22%] -top-1";

export function useTabBarShown() {
  return typeof useUserId() === "string";
}

function Label({ children }: { children: ReactNode }) {
  return (
    <span className="block h-9 text-center text-xs leading-normal tracking-[-0.02em] hyphens-none break-normal">
      {children}
    </span>
  );
}

function MoreTab() {
  const panel = useId();
  const pathname = useLocation({ select: (location) => location.pathname });
  const matchRoute = useMatchRoute();
  const [openAt, setOpenAt] = useState<string | null>(null);
  const region = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const open = openAt === pathname;
  const isHere = (to: (typeof more)[number]["to"]) =>
    matchRoute({ to, fuzzy: true }) !== false;
  const current = more.some(({ to }) => isHere(to));

  useEffect(() => {
    if (!open) return;
    const away = (event: PointerEvent) => {
      if (!region.current?.contains(event.target as Node)) setOpenAt(null);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (region.current?.contains(document.activeElement)) {
        button.current?.focus();
      }
      setOpenAt(null);
    };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", away);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  function leave(event: FocusEvent<HTMLDivElement>) {
    const next = event.relatedTarget;
    if (next && !event.currentTarget.contains(next)) setOpenAt(null);
  }

  return (
    <div ref={region} onBlur={leave} className="flex min-w-0">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={panel}
        data-current={current}
        onClick={() => setOpenAt(open ? null : pathname)}
        className={cn(tab, "w-full")}
      >
        <Ellipsis aria-hidden="true" className="size-[22px] shrink-0" />
        <Label>
          More
          {current && (
            <span className="sr-only"> (current page is in More)</span>
          )}
        </Label>
        {current && (
          <CurrentBar group="tab-bar-current" className={currentBar} />
        )}
      </button>
      <div
        id={panel}
        hidden={!open}
        className="absolute right-[calc(env(safe-area-inset-right)+0.5rem)] bottom-full mb-1 min-w-45 rounded-md border border-line-strong bg-paper p-2"
      >
        {more.map(({ to, label }) => (
          <Link
            key={to}
            to={to}
            className={panelLink}
            onClick={() => {
              setOpenAt(null);
              if (isHere(to)) button.current?.focus();
            }}
          >
            {label}
          </Link>
        ))}
      </div>
    </div>
  );
}

export function TabBar() {
  const isCurrent = useIsCurrent();
  return (
    <m.nav
      layoutScroll
      aria-label="Main"
      data-tab-bar=""
      className={cn(
        "fixed inset-x-0 bottom-0 z-20 grid grid-cols-5 border-t border-line bg-paper pt-1 pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] text-ink lg:hidden print:hidden",
        BAR_HEIGHT,
      )}
    >
      {tabs.map((destination) => {
        const { to, label, icon: Icon } = destination;
        const current = isCurrent(destination);
        return (
          <Link
            key={to}
            to={to}
            aria-current={current ? "page" : undefined}
            className={tab}
          >
            <Icon aria-hidden="true" className="size-[22px] shrink-0" />
            <Label>{label}</Label>
            {current && (
              <CurrentBar group="tab-bar-current" className={currentBar} />
            )}
          </Link>
        );
      })}
      <MoreTab />
    </m.nav>
  );
}
