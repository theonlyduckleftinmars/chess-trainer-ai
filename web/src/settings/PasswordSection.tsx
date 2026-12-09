import { useState } from "react";
import { auth } from "@/auth/client";
import { emailSent, errorCodeOf } from "@/auth/errorCode";
import { forgotPasswordSent, messageFor } from "@/auth/messages";
import { useUserEmail } from "@/auth/session";
import { Button } from "@/components/ui/button";

export function PasswordSection() {
  const email = useUserEmail();
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<{ text: string; failed: boolean }>();

  async function send() {
    if (email === undefined) return;
    setSending(true);
    setNotice(undefined);
    const code = await errorCodeOf(auth.resetPasswordForEmail(email));
    setSending(false);
    setNotice(
      emailSent(code)
        ? { text: forgotPasswordSent, failed: false }
        : { text: messageFor(code), failed: true },
    );
  }

  return (
    <section aria-labelledby="password-heading" className="grid gap-4">
      <h2 id="password-heading" className="text-lg font-semibold">
        Password
      </h2>
      <Button
        variant="outline"
        disabled={sending || email === undefined}
        className="justify-self-start"
        onClick={send}
      >
        Email me a link to change my password
      </Button>
      <p role="status" className="text-sm">
        {notice && !notice.failed ? notice.text : ""}
      </p>
      {notice?.failed && (
        <p role="alert" className="text-sm text-destructive">
          {notice.text}
        </p>
      )}
    </section>
  );
}
