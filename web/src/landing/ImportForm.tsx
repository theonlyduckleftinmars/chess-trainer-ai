import { zodResolver } from "@hookform/resolvers/zod";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { ErrorMark } from "@/components/ErrorLine";
import { errorText, fieldLabel } from "@/components/printStyles";
import { ArrowGlyph, Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { saveLandingLink } from "@/lib/landingLink";
import { linkSchema, type LinkValues } from "@/lib/linkSchema";
import { cn, focusRing } from "@/lib/utils";
import { siteNames, type Site } from "@/lib/vocab";
import { SiteMark } from "./Marks";

const SITE_ORDER: readonly Site[] = ["lichess", "chesscom"];
const NEXT_STEP = "Next: create your free account. Your games import after.";

const toggle = cn(
  "inline-flex h-11 items-center gap-2 rounded-sm border border-line-strong bg-paper px-3 text-small font-medium text-muted transition-colors duration-150 sm:px-4",
  "aria-pressed:border-ink aria-pressed:text-ink aria-pressed:inset-ring-1 aria-pressed:inset-ring-ink",
  focusRing,
);

export function ImportForm() {
  const navigate = useNavigate();
  const [status, setStatus] = useState("");
  const {
    register,
    handleSubmit,
    setValue,
    watch,
    formState: { errors },
  } = useForm<LinkValues>({
    resolver: zodResolver(linkSchema),
    defaultValues: { site: "lichess", username: "" },
  });
  const site = watch("site");
  const error = errors.username?.message;

  function begin(values: LinkValues) {
    saveLandingLink(values);
    setStatus(NEXT_STEP);
    void navigate({ to: "/sign-up" });
  }

  return (
    <form
      id="import"
      noValidate
      onSubmit={handleSubmit(begin)}
      className="grid max-w-[519px] gap-2 sm:gap-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <Label
          htmlFor="username"
          className={cn(fieldLabel, "min-h-11 text-small")}
        >
          Username
        </Label>
        <div role="group" aria-label="Site" className="flex gap-2">
          {SITE_ORDER.map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={site === option}
              className={toggle}
              onClick={() => setValue("site", option)}
            >
              <SiteMark site={option} />
              {siteNames[option]}
            </button>
          ))}
        </div>
      </div>
      <Input
        id="username"
        autoComplete="username"
        autoCapitalize="none"
        spellCheck={false}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? "username-error" : undefined}
        className="max-sm:h-12 md:text-base"
        {...register("username")}
      />
      {error && (
        <p id="username-error" className={errorText}>
          <ErrorMark />
          {error}
        </p>
      )}
      <Button
        type="submit"
        className="mt-1 max-sm:w-full sm:justify-self-start"
      >
        Import my games
        <ArrowGlyph />
      </Button>
      <p role="status" className="text-small text-muted empty:hidden">
        {status}
      </p>
    </form>
  );
}
