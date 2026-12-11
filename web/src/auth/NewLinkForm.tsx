import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { ErrorLine } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { auth } from "./client";
import { emailSent, errorCodeOf } from "./errorCode";
import { confirmationLinkSent, linkMessageFor } from "./messages";
import { TextField } from "./TextField";

const schema = z.object({ email: z.email("Enter a valid email address.") });

type Values = z.infer<typeof schema>;

export function NewLinkForm() {
  const [sent, setSent] = useState(false);
  const [formError, setFormError] = useState<string>();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) });

  async function onSubmit({ email }: Values) {
    setFormError(undefined);
    setSent(false);
    const code = await errorCodeOf(auth.resend({ type: "signup", email }));
    if (emailSent(code)) {
      setSent(true);
    } else {
      setFormError(linkMessageFor(code));
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid gap-4">
      <TextField
        label="Email"
        type="email"
        autoComplete="email"
        error={errors.email?.message}
        {...register("email")}
      />
      {formError && <ErrorLine>{formError}</ErrorLine>}
      <FormButton type="submit" busy={isSubmitting} busyLabel="Sending...">
        Send a new link
      </FormButton>
      <p role="status">{sent ? confirmationLinkSent : ""}</p>
    </form>
  );
}
