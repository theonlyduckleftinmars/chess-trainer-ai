import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { generalMessage } from "@/auth/messages";
import { signOutHere, useUserId } from "@/auth/session";
import { Button } from "@/components/ui/button";
import { APP_NAME } from "@/lib/appName";
import { cn, frame } from "@/lib/utils";
import { destinations } from "./destinations";
import { TabBar, useTabBarShown } from "./TabBar";

const onBand =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-foreground";
const bandButton = cn(
  "h-11 border-primary-foreground/55 bg-transparent px-4 font-semibold text-primary-foreground shadow-none",
  "hover:bg-primary-foreground/12 hover:text-primary-foreground",
  "focus-visible:border-primary-foreground focus-visible:ring-primary-foreground focus-visible:ring-offset-primary",
);
const navLink = cn(
  onBand,
  "inline-flex min-h-11 items-center border-y-3 border-transparent px-1.5 font-medium whitespace-nowrap text-on-spot-2 transition-colors hover:text-primary-foreground",
  "aria-[current=page]:border-b-primary-foreground aria-[current=page]:text-primary-foreground",
);

function Wordmark() {
  return (
    <Link
      to="/"
      className={cn(
        onBand,
        "inline-flex min-h-11 items-center gap-2 text-[1.375rem] font-extrabold tracking-[-0.01em] font-stretch-[68%]",
      )}
    >
      <span
        aria-hidden="true"
        className="grid size-[1.375rem] grid-cols-2 grid-rows-2 border-[1.5px] border-current"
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
        <span
          role="alert"
          className="rounded-sm bg-background px-2 py-1 text-sm text-destructive"
        >
          {generalMessage}
        </span>
      )}
      <Button
        variant="outline"
        size="sm"
        className={bandButton}
        onClick={signOut}
      >
        Sign out
      </Button>
    </div>
  );
}

function SignedOutActions({ loading }: { loading: boolean }) {
  if (loading) return <span className="ml-auto text-sm">Loading...</span>;
  return (
    <Button
      asChild
      variant="outline"
      size="sm"
      className={cn(bandButton, "ml-auto")}
    >
      <Link to="/sign-in">Sign in</Link>
    </Button>
  );
}

const band = (wide: boolean) =>
  cn(
    "flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1 py-1.5 sm:gap-x-4",
    frame(wide),
    "lg:max-w-5xl",
  );

export function TopBar({ wide = false }: { wide?: boolean }) {
  const loading = useUserId() === undefined;
  const tabBar = useTabBarShown();

  return (
    <>
      <header className="bg-primary text-primary-foreground">
        {tabBar ? (
          <div className={band(wide)}>
            <Wordmark />
            <nav aria-label="Main" className="hidden gap-1 lg:flex">
              {destinations.map(({ to, label }) => (
                <Link key={to} to={to} className={navLink}>
                  {label}
                </Link>
              ))}
            </nav>
            <SignOutButton />
          </div>
        ) : (
          <nav aria-label="Main" className={band(wide)}>
            <Wordmark />
            <SignedOutActions loading={loading} />
          </nav>
        )}
      </header>
      {tabBar && <TabBar />}
    </>
  );
}
