import { zodResolver } from "@hookform/resolvers/zod";
import {
  Link,
  useNavigate,
  useRouteContext,
  useRouter,
} from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeading } from "@/components/PageHeading";
import { Button } from "@/components/ui/button";
import { textLink } from "@/lib/utils";
import { auth, storageKey } from "./client";
import { errorCodeOf, sessionExpired } from "./errorCode";
import { linkMessageFor, messageFor } from "./messages";
import { passwordRule } from "./passwordRule";
import { TextField } from "./TextField";

const schema = z.object({ password: passwordRule });

type Values = z.infer<typeof schema>;

type Account = { id: string; email: string };

export function ResetPasswordPage() {
  const { user } = useRouteContext({ from: "/reset-password" });
  const router = useRouter();

  useEffect(() => {
    const { data } = auth.onAuthStateChange((_event, session) => {
      if (session?.user.id !== user.id) void router.invalidate();
    });
    // Chrome can deliver the auth event before the new session can be read in this tab.
    const onStorage = (event: StorageEvent) => {
      if (event.key === storageKey) void router.invalidate();
    };
    window.addEventListener("storage", onStorage);
    return () => {
      data.subscription.unsubscribe();
      window.removeEventListener("storage", onStorage);
    };
  }, [router, user.id]);

  return <NewPasswordForm key={user.id} user={user} />;
}

function NewPasswordForm({ user }: { user: Account }) {
  const router = useRouter();
  const navigate = useNavigate();
  const [shown, setShown] = useState(false);
  const [expiredCode, setExpiredCode] = useState<string>();
  const [formError, setFormError] = useState<string>();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) });

  async function onSubmit({ password }: Values) {
    setFormError(undefined);
    const { data, error } = await auth.getSession();
    if (!error && data.session?.user.id !== user.id) {
      await router.invalidate();
      return;
    }
    const code = await errorCodeOf(auth.updateUser({ password }));
    if (code === null) {
      await navigate({ to: "/games", state: { passwordChanged: true } });
    } else if (code === "weak_password" || code === "same_password") {
      setError(
        "password",
        { message: messageFor(code) },
        { shouldFocus: true },
      );
    } else if (sessionExpired(code)) {
      setExpiredCode(code);
    } else {
      setFormError(linkMessageFor(code));
    }
  }

  if (expiredCode !== undefined) {
    return (
      <>
        <PageHeading>Link expired</PageHeading>
        <p>{messageFor(expiredCode)}</p>
        <p className="mt-4">
          <Link to="/forgot-password" className={textLink}>
            Send a new link
          </Link>
        </p>
      </>
    );
  }

  return (
    <>
      <PageHeading>Choose a new password</PageHeading>
      <p className="mb-4">
        Changing the password for <strong>{user.email}</strong>. If that isn't
        your email address, sign out.
      </p>
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid gap-4">
        <TextField
          label="New password"
          type={shown ? "text" : "password"}
          autoComplete="new-password"
          hint="At least 12 characters."
          error={errors.password?.message}
          {...register("password")}
        />
        <Button
          type="button"
          variant="outline"
          size="sm"
          aria-pressed={shown}
          className="justify-self-start"
          onClick={() => setShown(!shown)}
        >
          Show password
        </Button>
        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Saving..." : "Save new password"}
        </Button>
      </form>
    </>
  );
}
