import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { generalMessage } from "@/auth/messages";
import { signOutHere, useUserId } from "@/auth/session";
import { Button } from "@/components/ui/button";
import { APP_NAME } from "@/lib/appName";
import { cn, frame } from "@/lib/utils";

const onBand =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-foreground";
const bandButton = cn(
  "h-11 border-primary-foreground/55 bg-transparent px-4 font-semibold text-primary-foreground shadow-none",
  "hover:bg-primary-foreground/12 hover:text-primary-foreground",
  "focus-visible:border-primary-foreground focus-visible:ring-primary-foreground focus-visible:ring-offset-primary",
);
const navLink = cn(
  onBand,
  "inline-flex min-h-11 items-center border-y-3 border-transparent px-1.5 font-medium whitespace-nowrap text-on-spot-2 transition-colors hover:text-primary-foreground max-sm:text-sm",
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

function Actions({ userId }: { userId: string | null | undefined }) {
  if (userId === undefined) {
    return <span className="ml-auto text-sm">Loading...</span>;
  }
  if (userId === null) {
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
  return (
    <>
      <div className="flex gap-1 max-sm:order-3 max-sm:-mx-6 max-sm:grow max-sm:basis-full max-sm:flex-wrap max-sm:justify-between max-sm:gap-0 max-sm:border-t max-sm:border-primary-foreground/18 max-sm:px-4">
        <Link to="/games" className={navLink}>
          Games
        </Link>
        <Link to="/repertoire" className={navLink}>
          Repertoire
        </Link>
        <Link to="/weaknesses" className={navLink}>
          Weak spots
        </Link>
        <Link to="/settings" className={navLink}>
          Settings
        </Link>
      </div>
      <SignOutButton />
    </>
  );
}

export function TopBar({ wide = false }: { wide?: boolean }) {
  const userId = useUserId();

  return (
    <header className="bg-primary text-primary-foreground">
      <nav
        aria-label="Main"
        className={cn(
          "flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1 py-1.5 sm:gap-x-4",
          frame(wide),
        )}
      >
        <Wordmark />
        <Actions userId={userId} />
      </nav>
    </header>
  );
}
