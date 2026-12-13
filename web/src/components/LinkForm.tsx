import { zodResolver } from "@hookform/resolvers/zod";
import type { ReactNode } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { fieldLabel } from "@/components/printStyles";
import { TextField } from "@/auth/TextField";
import type { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";
import { siteNames, sites, type Site } from "@/lib/vocab";

export const linkSchema = z.object({
  site: z.enum(sites),
  username: z
    .string()
    .trim()
    .regex(
      /^[A-Za-z0-9_-]{2,30}$/,
      "Use 2 to 30 letters, numbers, hyphens or underscores.",
    ),
});

type Values = z.infer<typeof linkSchema>;
export type { Values as LinkValues };

export function LinkForm({
  fixedSite,
  submitLabel,
  pendingLabel,
  pending,
  error,
  onLink,
  children,
}: {
  fixedSite?: Site;
  submitLabel: string;
  pendingLabel: string;
  pending: boolean;
  error: ApiError | null;
  onLink: (values: Values) => void;
  children?: ReactNode;
}) {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Values>({
    resolver: zodResolver(linkSchema),
    defaultValues: { site: fixedSite ?? "chesscom" },
  });

  return (
    <form onSubmit={handleSubmit(onLink)} noValidate className="grid gap-4">
      {!fixedSite && (
        <fieldset className="grid gap-2">
          <legend className={cn(fieldLabel, "mb-1 text-sm")}>Site</legend>
          {sites.map((site) => (
            <label key={site} className="flex min-h-11 items-center gap-3">
              <input
                type="radio"
                value={site}
                className="size-5 accent-spot focus-visible:outline-2 focus-visible:outline-offset-2"
                {...register("site")}
              />
              {siteNames[site]}
            </label>
          ))}
        </fieldset>
      )}
      <TextField
        label={fixedSite ? `${siteNames[fixedSite]} username` : "Username"}
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        error={errors.username?.message}
        {...register("username")}
      />
      {error && <FailureNotice error={error} />}
      <div className="flex flex-wrap items-center gap-4">
        <FormButton
          type="submit"
          disabled={pending}
          busy={pending && pendingLabel !== submitLabel}
          busyLabel={pendingLabel}
        >
          {submitLabel}
        </FormButton>
        {children}
      </div>
    </form>
  );
}
