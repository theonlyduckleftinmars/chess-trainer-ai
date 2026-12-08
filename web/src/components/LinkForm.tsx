import { zodResolver } from "@hookform/resolvers/zod";
import type { ReactNode } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { FailureNotice } from "@/components/FailureNotice";
import { TextField } from "@/auth/TextField";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api";
import { siteNames, sites, type Site } from "@/lib/vocab";

const schema = z.object({
  site: z.enum(sites),
  username: z
    .string()
    .trim()
    .regex(
      /^[A-Za-z0-9_-]{2,30}$/,
      "Use 2 to 30 letters, numbers, hyphens or underscores.",
    ),
});

type Values = z.infer<typeof schema>;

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
    resolver: zodResolver(schema),
    defaultValues: { site: fixedSite ?? "chesscom" },
  });

  return (
    <form onSubmit={handleSubmit(onLink)} noValidate className="grid gap-4">
      {!fixedSite && (
        <fieldset className="grid gap-2">
          <legend className="mb-2 text-sm font-medium">Site</legend>
          {sites.map((site) => (
            <label key={site} className="flex items-center gap-2 text-sm">
              <input type="radio" value={site} {...register("site")} />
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
      <div className="flex items-center gap-4">
        <Button type="submit" disabled={pending}>
          {pending ? pendingLabel : submitLabel}
        </Button>
        {children}
      </div>
    </form>
  );
}
