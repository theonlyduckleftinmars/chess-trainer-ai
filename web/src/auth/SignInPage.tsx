import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useRouter, useSearch } from "@tanstack/react-router";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Card } from "@/components/Card";
import { ErrorLine } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { PageHeading } from "@/components/PageHeading";
import { linkRow, rowLink } from "@/components/printStyles";
import { firstPageFor } from "@/onboarding/firstPage";
import { auth } from "./client";
import { errorCodeOf } from "./errorCode";
import { messageFor } from "./messages";
import { ResendButton } from "./ResendButton";
import { TextField } from "./TextField";
import { safeReturnAddress } from "./urls";

const schema = z.object({
  email: z.email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});

type Values = z.infer<typeof schema>;

export function SignInPage() {
  const { redirect } = useSearch({ from: "/sign-in" });
  const router = useRouter();
  const queryClient = useQueryClient();
  const [refusal, setRefusal] = useState<{ code: string; email: string }>();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) });

  async function onSubmit({ email, password }: Values) {
    setRefusal(undefined);
    const code = await errorCodeOf(
      auth.signInWithPassword({ email, password }),
    );
    if (code === null) {
      const routePaths = Object.keys(router.routesByPath);
      router.history.push(
        safeReturnAddress(redirect, routePaths) ??
          (await firstPageFor(queryClient)),
      );
    } else {
      setRefusal({ code, email });
    }
  }

  return (
    <div className="max-w-md">
      <PageHeading>Sign in</PageHeading>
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
            autoComplete="current-password"
            error={errors.password?.message}
            {...register("password")}
          />
          {refusal && <ErrorLine>{messageFor(refusal.code)}</ErrorLine>}
          {refusal?.code === "email_not_confirmed" && (
            <ResendButton email={refusal.email} lockedAtStart={false} />
          )}
          <FormButton
            type="submit"
            busy={isSubmitting}
            busyLabel="Signing in..."
          >
            Sign in
          </FormButton>
        </form>
        <div className="mt-6 border-t pt-2">
          <p>
            <Link to="/forgot-password" className={rowLink}>
              Forgot your password?
            </Link>
          </p>
          <p className={linkRow}>
            New here?{" "}
            <Link to="/sign-up" className={rowLink}>
              Create an account
            </Link>
          </p>
        </div>
      </Card>
    </div>
  );
}
