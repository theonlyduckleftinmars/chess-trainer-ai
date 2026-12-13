import { zodResolver } from "@hookform/resolvers/zod";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Card } from "@/components/Card";
import { ErrorLine } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { PageHeading } from "@/components/PageHeading";
import { linkRow, rowLink } from "@/components/printStyles";
import { textLink } from "@/lib/utils";
import { auth } from "./client";
import { emailSent, errorCodeOf } from "./errorCode";
import { messageFor, signUpSent } from "./messages";
import { passwordRule } from "./passwordRule";
import { ResendButton } from "./ResendButton";
import { TextField } from "./TextField";

const schema = z.object({
  email: z.email("Enter a valid email address."),
  password: passwordRule,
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
      <div className="max-w-md">
        <PageHeading>Check your email</PageHeading>
        <Card className="grid gap-4">
          <p>{signUpSent}</p>
          <ResendButton email={sentTo} lockedAtStart />
          <p className="border-t pt-4">
            Already have an account?{" "}
            <Link to="/sign-in" className={textLink}>
              Sign in
            </Link>{" "}
            or{" "}
            <Link to="/forgot-password" className={textLink}>
              reset your password
            </Link>
          </p>
        </Card>
      </div>
    );
  }

  return (
    <div className="max-w-md">
      <PageHeading>Create your account</PageHeading>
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
          <TextField
            label="Password"
            type="password"
            autoComplete="new-password"
            hint="At least 12 characters."
            error={errors.password?.message}
            {...register("password")}
          />
          {formError && <ErrorLine>{formError}</ErrorLine>}
          <FormButton
            type="submit"
            busy={isSubmitting}
            busyLabel="Creating account..."
          >
            Create account
          </FormButton>
        </form>
        <div className="mt-6 border-t pt-2">
          <p className={linkRow}>
            Already have an account?{" "}
            <Link to="/sign-in" className={rowLink}>
              Sign in
            </Link>
          </p>
        </div>
      </Card>
    </div>
  );
}
