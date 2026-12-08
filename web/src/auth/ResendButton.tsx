import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { auth } from "./client";
import { emailSent, errorCodeOf } from "./errorCode";
import { messageFor, resendSent } from "./messages";

const RESEND_DELAY_MS = 60_000;

export function ResendButton({
  email,
  lockedAtStart,
}: {
  email: string;
  lockedAtStart: boolean;
}) {
  const [readyAt, setReadyAt] = useState(() =>
    lockedAtStart ? Date.now() + RESEND_DELAY_MS : 0,
  );
  const [now, setNow] = useState(() => Date.now());
  const [notice, setNotice] = useState<{ text: string; failed: boolean }>();
  const locked = now < readyAt;

  useEffect(() => {
    if (!locked) return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [locked]);

  async function resend() {
    const start = Date.now();
    setNow(start);
    setReadyAt(start + RESEND_DELAY_MS);
    setNotice(undefined);
    const code = await errorCodeOf(auth.resend({ type: "signup", email }));
    setNotice(
      emailSent(code)
        ? { text: resendSent, failed: false }
        : { text: messageFor(code), failed: true },
    );
  }

  return (
    <div className="grid justify-items-start gap-2">
      <Button
        type="button"
        variant="outline"
        disabled={locked}
        onClick={resend}
      >
        Send it again
      </Button>
      {locked && (
        <p className="text-sm text-muted-foreground">
          You can send it again in {Math.ceil((readyAt - now) / 1000)} seconds.
        </p>
      )}
      <p
        role="status"
        className={notice?.failed ? "text-sm text-destructive" : "text-sm"}
      >
        {notice?.text}
      </p>
    </div>
  );
}
