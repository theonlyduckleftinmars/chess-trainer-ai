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
import { useUserId } from "@/auth/session";
import { cn } from "@/lib/utils";
import { more, tabs } from "./destinations";

const BAR_HEIGHT =
  "h-[calc(var(--tab-bar-height)+env(safe-area-inset-bottom))]";

const onBar =
  "focus-visible:outline-2 focus-visible:-outline-offset-4 focus-visible:outline-primary-foreground";
const tab = cn(
  onBar,
  "relative flex min-w-0 flex-col items-center justify-center gap-0.5 px-0.5 font-medium text-on-spot-2 transition-colors hover:text-primary-foreground",
  "before:absolute before:inset-x-0 before:-top-[3px] before:h-[3px]",
  "aria-[current=page]:font-bold aria-[current=page]:text-primary-foreground aria-[current=page]:before:bg-primary-foreground",
  "data-[current=true]:font-bold data-[current=true]:text-primary-foreground data-[current=true]:before:bg-primary-foreground",
);
const panelLink = cn(
  onBar,
  "flex min-h-11 items-center px-4 font-medium text-on-spot-2 hover:text-primary-foreground",
  "aria-[current=page]:font-bold aria-[current=page]:text-primary-foreground",
);

export function useTabBarShown() {
  return typeof useUserId() === "string";
}

function Label({ children }: { children: ReactNode }) {
  return (
    <span className="block h-9 text-center text-xs leading-normal hyphens-none break-normal">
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
        <Ellipsis aria-hidden="true" className="size-5 shrink-0" />
        <Label>
          More
          {current && (
            <span className="sr-only"> (current page is in More)</span>
          )}
        </Label>
      </button>
      <div
        id={panel}
        hidden={!open}
        className="absolute right-[calc(env(safe-area-inset-right)+0.5rem)] bottom-full min-w-44 rounded-t-md border border-b-0 border-primary-foreground/55 bg-primary py-1"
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
  return (
    <nav
      aria-label="Main"
      data-tab-bar=""
      className={cn(
        "fixed inset-x-0 bottom-0 z-20 grid grid-cols-5 border-t border-primary-foreground/18 bg-primary pt-[3px] pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] text-primary-foreground lg:hidden print:hidden",
        BAR_HEIGHT,
      )}
    >
      {tabs.map(({ to, label, icon: Icon }) => (
        <Link key={to} to={to} className={tab}>
          <Icon aria-hidden="true" className="size-5 shrink-0" />
          <Label>{label}</Label>
        </Link>
      ))}
      <MoreTab />
    </nav>
  );
}
