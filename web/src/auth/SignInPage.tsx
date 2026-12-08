import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useRouter, useSearch } from "@tanstack/react-router";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { firstPageFor } from "@/onboarding/firstPage";
import { textLink } from "@/lib/utils";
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
    <>
      <PageHeading>Sign in</PageHeading>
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
          autoComplete="current-password"
          error={errors.password?.message}
          {...register("password")}
        />
        {refusal && (
          <p role="alert" className="text-sm text-destructive">
            {messageFor(refusal.code)}
          </p>
        )}
        {refusal?.code === "email_not_confirmed" && (
          <ResendButton email={refusal.email} lockedAtStart={false} />
        )}
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Signing in..." : "Sign in"}
        </Button>
      </form>
      <p className="mt-4">
        <Link to="/forgot-password" className={textLink}>
          Forgot your password?
        </Link>
      </p>
      <p className="mt-2">
        New here?{" "}
        <Link to="/sign-up" className={textLink}>
          Create an account
        </Link>
      </p>
    </>
  );
}
