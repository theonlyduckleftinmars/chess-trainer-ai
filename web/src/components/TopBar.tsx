import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { generalMessage } from "@/auth/messages";
import { signOutHere, useUserId } from "@/auth/session";
import { Button } from "@/components/ui/button";
import { APP_NAME } from "@/lib/appName";
import { cn, textLink } from "@/lib/utils";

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
    <>
      {failed && (
        <span role="alert" className="text-sm text-destructive">
          {generalMessage}
        </span>
      )}
      <Button variant="outline" size="sm" onClick={signOut}>
        Sign out
      </Button>
    </>
  );
}

function Actions({ userId }: { userId: string | null | undefined }) {
  if (userId === undefined) return <span className="text-sm">Loading...</span>;
  if (userId === null) {
    return (
      <Button asChild variant="outline" size="sm">
        <Link to="/sign-in">Sign in</Link>
      </Button>
    );
  }
  return (
    <>
      <Link to="/games" className={textLink}>
        Games
      </Link>
      <Link to="/repertoire" className={textLink}>
        Repertoire
      </Link>
      <Link to="/settings" className={textLink}>
        Settings
      </Link>
      <SignOutButton />
    </>
  );
}

export function TopBar({ wide = false }: { wide?: boolean }) {
  const userId = useUserId();

  return (
    <header className="border-b">
      <nav
        aria-label="Main"
        className={cn(
          "mx-auto flex flex-wrap items-center justify-between gap-x-4 gap-y-2 p-4",
          wide ? "max-w-5xl" : "max-w-2xl",
        )}
      >
        <Link to="/" className="font-semibold">
          {APP_NAME}
        </Link>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Actions userId={userId} />
        </div>
      </nav>
    </header>
  );
}
