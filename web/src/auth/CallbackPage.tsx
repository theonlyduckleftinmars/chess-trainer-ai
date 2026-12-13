import {
  Link,
  useLoaderData,
  useLocation,
  useNavigate,
} from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { Card } from "@/components/Card";
import { ErrorLine } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { PageHeading } from "@/components/PageHeading";
import { rowLink } from "@/components/printStyles";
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
    <Link to="/sign-in" className={rowLink}>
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
      <div className="max-w-md">
        <PageHeading>Email confirmed</PageHeading>
        <Card>
          <p>{emailConfirmed}</p>
          {signInLink}
        </Card>
      </div>
    );
  }

  if (code === "otp_expired") {
    return (
      <div className="max-w-md">
        <PageHeading>Link expired</PageHeading>
        <Card className="grid gap-4">
          <ErrorLine>{messageFor(code)}</ErrorLine>
          {signInLink}
          {signUp ? (
            <NewLinkForm />
          ) : (
            <p>
              <Link to="/forgot-password" className={rowLink}>
                Send a new link
              </Link>
            </p>
          )}
        </Card>
      </div>
    );
  }

  return (
    <div className="max-w-md">
      <PageHeading>
        {signUp ? "Confirm your email" : "Reset your password"}
      </PageHeading>
      <Card className="grid gap-4">
        {code !== undefined && <ErrorLine>{linkMessageFor(code)}</ErrorLine>}
        <FormButton onClick={press} busy={pending}>
          {signUp ? "Confirm my email" : "Choose a new password"}
        </FormButton>
        <p className="text-muted-foreground">{notAskedFor}</p>
      </Card>
    </div>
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
      <div className="max-w-md">
        <PageHeading>Open the link again</PageHeading>
        <Card>
          <p className="mb-4">{openLinkAgain}</p>
          {signInLink}
        </Card>
      </div>
    );
  }

  return <PendingLink key={taken.count} link={taken.link} />;
}
