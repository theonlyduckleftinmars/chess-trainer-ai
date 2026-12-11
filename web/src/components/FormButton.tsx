import type { ComponentProps } from "react";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";

const looks = {
  default: "hover:bg-primary-hover",
  outline: "bg-paper shadow-none hover:border-spot",
  ghost: "",
  destructive: "",
  secondary: "",
  link: "",
};

const inactive = [
  "disabled:pointer-events-auto disabled:cursor-not-allowed disabled:border disabled:border-border disabled:bg-transparent disabled:text-muted-foreground disabled:opacity-100",
  "aria-disabled:pointer-events-auto aria-disabled:cursor-not-allowed aria-disabled:border aria-disabled:border-border aria-disabled:bg-transparent aria-disabled:text-muted-foreground aria-disabled:opacity-100",
];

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
        "h-auto min-h-11 px-4 text-center font-semibold whitespace-normal has-[>svg]:px-4",
        looks[variant ?? "default"],
        inactive,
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
