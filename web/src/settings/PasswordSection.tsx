import { useState } from "react";
import { auth } from "@/auth/client";
import { emailSent, errorCodeOf } from "@/auth/errorCode";
import { forgotPasswordSent, messageFor } from "@/auth/messages";
import { useUserEmail } from "@/auth/session";
import { ErrorLine } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { Card } from "@/components/Card";
import { sectionTitle } from "@/components/printStyles";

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
    <Card
      as="section"
      aria-labelledby="password-heading"
      className="grid gap-4"
    >
      <h2 id="password-heading" className={sectionTitle}>
        Password
      </h2>
      <FormButton
        variant="outline"
        disabled={email === undefined}
        busy={sending}
        className="-ml-2 justify-self-start text-left"
        onClick={send}
      >
        Email me a link to change my password
      </FormButton>
      <p role="status" className="text-sm">
        {notice && !notice.failed ? notice.text : ""}
      </p>
      {notice?.failed && <ErrorLine>{notice.text}</ErrorLine>}
    </Card>
  );
}
