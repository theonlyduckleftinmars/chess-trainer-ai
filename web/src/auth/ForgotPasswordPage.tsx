import { zodResolver } from "@hookform/resolvers/zod";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Card } from "@/components/Card";
import { ErrorLine } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { PageHeading } from "@/components/PageHeading";
import { rowLink } from "@/components/printStyles";
import { auth } from "./client";
import { emailSent, errorCodeOf } from "./errorCode";
import { forgotPasswordSent, messageFor } from "./messages";
import { TextField } from "./TextField";

const schema = z.object({ email: z.email("Enter a valid email address.") });

type Values = z.infer<typeof schema>;

export function ForgotPasswordPage() {
  const [sent, setSent] = useState(false);
  const [formError, setFormError] = useState<string>();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) });

  async function onSubmit({ email }: Values) {
    setFormError(undefined);
    const code = await errorCodeOf(auth.resetPasswordForEmail(email));
    if (emailSent(code)) {
      setSent(true);
    } else {
      setFormError(messageFor(code));
    }
  }

  if (sent) {
    return (
      <div className="max-w-md">
        <PageHeading>Check your email</PageHeading>
        <Card>
          <p>{forgotPasswordSent}</p>
          <p className="mt-4">
            <Link to="/sign-in" className={rowLink}>
              Back to sign in
            </Link>
          </p>
        </Card>
      </div>
    );
  }

  return (
    <div className="max-w-md">
      <PageHeading>Forgot your password?</PageHeading>
      <Card>
        <form
          onSubmit={handleSubmit(onSubmit)}
          noValidate
          className="grid gap-4"
        >
          <TextField
            label="Email"
            type="email"
            autoComplete="email"
            error={errors.email?.message}
            {...register("email")}
          />
          {formError && <ErrorLine>{formError}</ErrorLine>}
          <FormButton type="submit" busy={isSubmitting} busyLabel="Sending...">
            Email me a link
          </FormButton>
        </form>
        <div className="mt-6 border-t pt-2">
          <p>
            <Link to="/sign-in" className={rowLink}>
              Back to sign in
            </Link>
          </p>
        </div>
      </Card>
    </div>
  );
}
