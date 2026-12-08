import { zodResolver } from "@hookform/resolvers/zod";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { textLink } from "@/lib/utils";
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
      <>
        <PageHeading>Check your email</PageHeading>
        <p>{forgotPasswordSent}</p>
        <p className="mt-4">
          <Link to="/sign-in" className={textLink}>
            Back to sign in
          </Link>
        </p>
      </>
    );
  }

  return (
    <>
      <PageHeading>Forgot your password?</PageHeading>
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid gap-4">
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register("email")}
        />
        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Sending..." : "Email me a link"}
        </Button>
      </form>
      <p className="mt-4">
        <Link to="/sign-in" className={textLink}>
          Back to sign in
        </Link>
      </p>
    </>
  );
}
