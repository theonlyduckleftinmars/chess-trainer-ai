import { useId, type ComponentProps } from "react";
import { ErrorMark } from "@/components/ErrorLine";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function TextField({
  label,
  hint,
  error,
  ...input
}: { label: string; hint?: string; error?: string } & ComponentProps<
  typeof Input
>) {
  const id = useId();
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`]
    .filter(Boolean)
    .join(" ");

  return (
    <div className="grid gap-2">
      <Label htmlFor={id} className="leading-[1.45] font-semibold">
        {label}
      </Label>
      <Input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className="h-11 bg-paper shadow-none md:text-base"
        {...input}
      />
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">
          {hint}
        </p>
      )}
      {error && (
        <p
          id={`${id}-error`}
          className="flex items-start gap-2 text-sm font-medium text-destructive"
        >
          <ErrorMark />
          {error}
        </p>
      )}
    </div>
  );
}
