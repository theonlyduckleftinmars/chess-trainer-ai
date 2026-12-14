import { zodResolver } from "@hookform/resolvers/zod";
import { Link, Navigate, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Card } from "@/components/Card";
import { ErrorLine } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { PageHeading } from "@/components/PageHeading";
import { rowLink } from "@/components/printStyles";
import { UserChanging } from "@/components/UserChanging";
import { auth } from "./client";
import { errorCodeOf, sessionExpired } from "./errorCode";
import { linkMessageFor, messageFor } from "./messages";
import { passwordRule } from "./passwordRule";
import {
  adoptStoredUser,
  currentUserId,
  useUserEmail,
  useUserId,
} from "./session";
import { TextField } from "./TextField";

const schema = z.object({ password: passwordRule });

type Values = z.infer<typeof schema>;

type Account = { id: string; email: string };

export function ResetPasswordPage() {
  const userId = useUserId();
  const email = useUserEmail();

  if (userId === undefined) return <UserChanging />;
  if (userId === null || !email) {
    return <Navigate to="/forgot-password" replace />;
  }
  return <NewPasswordForm key={userId} user={{ id: userId, email }} />;
}

function NewPasswordForm({ user }: { user: Account }) {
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
    const switched = !error && data.session?.user.id !== user.id;
    if (currentUserId() !== user.id || switched) {
      adoptStoredUser();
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
      <div className="max-w-md">
        <PageHeading>Link expired</PageHeading>
        <Card>
          <p>{messageFor(expiredCode)}</p>
          <p className="mt-4">
            <Link to="/forgot-password" className={rowLink}>
              Send a new link
            </Link>
          </p>
        </Card>
      </div>
    );
  }

  return (
    <div className="max-w-md">
      <PageHeading>Choose a new password</PageHeading>
      <Card>
        <p className="mb-4">
          Changing the password for <strong>{user.email}</strong>. If that isn't
          your email address, sign out.
        </p>
        <form
          onSubmit={handleSubmit(onSubmit)}
          noValidate
          className="grid gap-4"
        >
          <TextField
            label="New password"
            type={shown ? "text" : "password"}
            autoComplete="new-password"
            hint="At least 12 characters."
            error={errors.password?.message}
            {...register("password")}
          />
          <FormButton
            type="button"
            variant="outline"
            aria-pressed={shown}
            className="justify-self-start"
            onClick={() => setShown(!shown)}
          >
            Show password
          </FormButton>
          {formError && <ErrorLine>{formError}</ErrorLine>}
          <FormButton type="submit" busy={isSubmitting} busyLabel="Saving...">
            Save new password
          </FormButton>
        </form>
      </Card>
    </div>
  );
}
