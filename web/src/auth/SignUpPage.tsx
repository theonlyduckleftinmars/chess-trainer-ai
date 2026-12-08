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
import { messageFor, signUpSent } from "./messages";
import { ResendButton } from "./ResendButton";
import { TextField } from "./TextField";

const MAX_PASSWORD_BYTES = 72;
const utf8 = new TextEncoder();

const schema = z.object({
  email: z.email("Enter a valid email address."),
  password: z
    .string()
    .min(12, "Use at least 12 characters.")
    .refine(
      (value) => utf8.encode(value).length <= MAX_PASSWORD_BYTES,
      `Use at most ${MAX_PASSWORD_BYTES} bytes. Accented letters and emoji count for more than one.`,
    ),
});

type Values = z.infer<typeof schema>;

export function SignUpPage() {
  const [sentTo, setSentTo] = useState<string>();
  const [formError, setFormError] = useState<string>();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) });

  async function onSubmit({ email, password }: Values) {
    setFormError(undefined);
    const code = await errorCodeOf(auth.signUp({ email, password }));
    if (emailSent(code)) {
      setSentTo(email);
    } else if (code === "weak_password") {
      setError(
        "password",
        { message: messageFor(code) },
        { shouldFocus: true },
      );
    } else if (code === "email_address_invalid") {
      setError("email", { message: messageFor(code) }, { shouldFocus: true });
    } else {
      setFormError(messageFor(code));
    }
  }

  if (sentTo !== undefined) {
    return (
      <>
        <PageHeading>Check your email</PageHeading>
        <div className="grid gap-4">
          <p>{signUpSent}</p>
          <ResendButton email={sentTo} lockedAtStart />
          <p>
            Already have an account?{" "}
            <Link to="/sign-in" className={textLink}>
              Sign in
            </Link>{" "}
            or{" "}
            <Link to="/forgot-password" className={textLink}>
              reset your password
            </Link>
          </p>
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeading>Create your account</PageHeading>
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid gap-4">
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register("email")}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="new-password"
          hint="At least 12 characters."
          error={errors.password?.message}
          {...register("password")}
        />
        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Creating account..." : "Create account"}
        </Button>
      </form>
      <p className="mt-4">
        Already have an account?{" "}
        <Link to="/sign-in" className={textLink}>
          Sign in
        </Link>
      </p>
    </>
  );
}
