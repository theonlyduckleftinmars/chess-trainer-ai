import type { ComponentProps } from "react";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";

export function FormButton({
  variant = "default",
  busy = false,
  busyLabel,
  disabled,
  className,
  children,
  ...props
}: Omit<ComponentProps<typeof Button>, "size"> & {
  busy?: boolean;
  busyLabel?: string;
}) {
  return (
    <Button
      variant={variant}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      className={cn(
        "h-auto min-h-11 py-2 text-center whitespace-normal",
        className,
      )}
      {...props}
    >
      {busy ? (
        <>
          <Spinner />
          {busyLabel ?? children}
        </>
      ) : (
        children
      )}
    </Button>
  );
}
