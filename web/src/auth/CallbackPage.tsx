import {
  Link,
  useLoaderData,
  useLocation,
  useNavigate,
} from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { textLink } from "@/lib/utils";
import { auth, confirmationAuth } from "./client";
import { takeEmailLink, type EmailLink } from "./emailLink";
import { errorCodeOf } from "./errorCode";
import {
  emailConfirmed,
  linkMessageFor,
  messageFor,
  notAskedFor,
  openLinkAgain,
} from "./messages";
import { NewLinkForm } from "./NewLinkForm";

const signInLink = (
  <p>
    <Link to="/sign-in" className={textLink}>
      Sign in
    </Link>
  </p>
);

async function confirmEmail(tokenHash: string) {
  try {
    return await errorCodeOf(
      confirmationAuth.verifyOtp({ type: "signup", token_hash: tokenHash }),
    );
  } finally {
    await errorCodeOf(confirmationAuth.signOut({ scope: "local" }));
  }
}

function PendingLink({ link }: { link: EmailLink }) {
  const navigate = useNavigate();
  const [pending, setPending] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [code, setCode] = useState<string>();
  const signUp = link.type === "signup";
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  async function press() {
    setPending(true);
    setCode(undefined);
    const failure = signUp
      ? await confirmEmail(link.token_hash)
      : await errorCodeOf(
          auth.verifyOtp({ type: "recovery", token_hash: link.token_hash }),
        );
    if (failure !== null) {
      setCode(failure);
    } else if (signUp) {
      setConfirmed(true);
    } else if (mounted.current) {
      await navigate({ to: "/reset-password" });
    }
    setPending(false);
  }

  if (confirmed) {
    return (
      <>
        <PageHeading>Email confirmed</PageHeading>
        <p>{emailConfirmed}</p>
        {signInLink}
      </>
    );
  }

  if (code === "otp_expired") {
    return (
      <>
        <PageHeading>Link expired</PageHeading>
        <div className="grid gap-4">
          <p role="alert">{messageFor(code)}</p>
          {signInLink}
          {signUp ? (
            <NewLinkForm />
          ) : (
            <p>
              <Link to="/forgot-password" className={textLink}>
                Send a new link
              </Link>
            </p>
          )}
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeading>
        {signUp ? "Confirm your email" : "Reset your password"}
      </PageHeading>
      <div className="grid justify-items-start gap-4">
        {code !== undefined && (
          <p role="alert" className="text-sm text-destructive">
            {linkMessageFor(code)}
          </p>
        )}
        <Button onClick={press} disabled={pending}>
          {signUp ? "Confirm my email" : "Choose a new password"}
        </Button>
        <p>{notAskedFor}</p>
      </div>
    </>
  );
}

export function CallbackPage() {
  const first = useLoaderData({ from: "/auth/callback" });
  const hash = useLocation({ select: (location) => location.hash });
  const [taken, setTaken] = useState({ link: first, count: 0 });

  useEffect(() => {
    if (hash === "") return;
    const link = takeEmailLink(hash);
    setTaken((previous) => ({ link, count: previous.count + 1 }));
  }, [hash]);

  if (taken.link === null) {
    return (
      <>
        <PageHeading>Open the link again</PageHeading>
        <p className="mb-4">{openLinkAgain}</p>
        {signInLink}
      </>
    );
  }

  return <PendingLink key={taken.count} link={taken.link} />;
}
