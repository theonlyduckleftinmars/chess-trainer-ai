import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { auth } from "@/auth/client";
import { errorCodeOf } from "@/auth/errorCode";
import { generalMessage } from "@/auth/messages";
import { isSignedIn } from "@/auth/session";
import { Button } from "@/components/ui/button";
import { textLink } from "@/lib/utils";

function SignOutButton() {
  const navigate = useNavigate();
  const [failed, setFailed] = useState(false);

  async function signOut() {
    setFailed(false);
    await errorCodeOf(auth.signOut({ scope: "local" }));
    if (await isSignedIn()) {
      setFailed(true);
    } else {
      await navigate({ to: "/" });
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

export function TopBar({ signedIn }: { signedIn: boolean }) {
  return (
    <header className="border-b">
      <nav
        aria-label="Main"
        className="mx-auto flex max-w-2xl items-center justify-between gap-4 p-4"
      >
        <Link to="/" className="font-semibold">
          Chess Coach
        </Link>
        <div className="flex items-center gap-4">
          {signedIn ? (
            <>
              <Link to="/games" className={textLink}>
                Games
              </Link>
              <SignOutButton />
            </>
          ) : (
            <Button asChild variant="outline" size="sm">
              <Link to="/sign-in">Sign in</Link>
            </Button>
          )}
        </div>
      </nav>
    </header>
  );
}
