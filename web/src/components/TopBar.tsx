import { Link, useNavigate } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import { LazyMotion } from "motion/react";
import { useState } from "react";
import { generalMessage } from "@/auth/messages";
import { signOutHere, useUserId } from "@/auth/session";
import { APP_NAME } from "@/lib/appName";
import { cn, frame, wideFrame } from "@/lib/utils";
import { CurrentBar } from "./CurrentBar";
import { destinations } from "./destinations";
import { errorText } from "./printStyles";
import { TabBar, useTabBarShown } from "./TabBar";

const loadFeatures = () =>
  import("@/lib/motionFeatures").then((module) => module.default);

const ring = "focus-visible:outline-2 focus-visible:outline-offset-2";
const navLink = cn(
  ring,
  "relative inline-flex min-h-11 items-center px-2 text-[0.9375rem] font-medium whitespace-nowrap text-ink",
  "before:absolute before:inset-x-2 before:bottom-1.5 before:h-0.5 before:origin-left before:scale-x-0 before:bg-current before:transition-transform before:duration-180 before:ease-[cubic-bezier(.2,.8,.2,1)] motion-reduce:before:transition-none",
  "hover:before:scale-x-100 focus-visible:before:scale-x-100 aria-[current=page]:before:hidden",
);
const secondary = cn(
  ring,
  "inline-flex min-h-11 items-center gap-1.5 px-2 text-[0.9375rem] font-medium whitespace-nowrap text-ink underline decoration-1 decoration-line-strong underline-offset-4 transition-colors hover:decoration-ink",
);

function Wordmark() {
  return (
    <Link
      to="/"
      className={cn(
        ring,
        "inline-flex min-h-11 items-center gap-2 text-xl font-medium tracking-[-0.02em]",
      )}
    >
      <span
        aria-hidden="true"
        className="grid size-4 shrink-0 grid-cols-2 grid-rows-2 border-[1.5px] border-current"
      >
        <span className="bg-current" />
        <span />
        <span />
        <span className="bg-current" />
      </span>
      {APP_NAME}
    </Link>
  );
}

function SignOutButton() {
  const navigate = useNavigate();
  const [failed, setFailed] = useState(false);

  async function signOut() {
    setFailed(false);
    if (await signOutHere()) {
      await navigate({ to: "/" });
    } else {
      setFailed(true);
    }
  }

  return (
    <div className="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-x-3 gap-y-1">
      {failed && (
        <span role="alert" className={errorText}>
          {generalMessage}
        </span>
      )}
      <button type="button" className={secondary} onClick={signOut}>
        Sign out
        <ArrowRight aria-hidden="true" className="size-3 shrink-0" />
      </button>
    </div>
  );
}

function SignedOutActions({ loading }: { loading: boolean }) {
  if (loading) {
    return <span className="ml-auto text-small text-muted">Loading...</span>;
  }
  return (
    <Link to="/sign-in" className={cn(secondary, "ml-auto")}>
      Sign in
      <ArrowRight aria-hidden="true" className="size-3 shrink-0" />
    </Link>
  );
}

const band = (wide: boolean, bleed: boolean) =>
  cn(
    "flex min-h-(--top-bar-height) flex-wrap items-center gap-x-3 gap-y-1 py-1.5 sm:gap-x-4 lg:gap-x-8",
    bleed ? wideFrame : cn(frame(wide), "lg:max-w-5xl"),
  );

export function TopBar({
  wide = false,
  bleed = false,
}: {
  wide?: boolean;
  bleed?: boolean;
}) {
  const loading = useUserId() === undefined;
  const tabBar = useTabBarShown();

  return (
    <LazyMotion features={loadFeatures}>
      <header className="border-b border-line bg-paper text-ink">
        {tabBar ? (
          <div className={band(wide, bleed)}>
            <Wordmark />
            <nav aria-label="Main" className="hidden lg:flex">
              {destinations.map(({ to, label }) => (
                <Link key={to} to={to} className={navLink}>
                  {({ isActive }) => (
                    <>
                      {label}
                      {isActive && (
                        <CurrentBar
                          group="top-bar-current"
                          className="inset-x-3 bottom-1.5"
                        />
                      )}
                    </>
                  )}
                </Link>
              ))}
            </nav>
            <SignOutButton />
          </div>
        ) : (
          <nav aria-label="Main" className={band(wide, bleed)}>
            <Wordmark />
            <SignedOutActions loading={loading} />
          </nav>
        )}
      </header>
      {tabBar && <TabBar />}
    </LazyMotion>
  );
}
