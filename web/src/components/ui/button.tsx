import * as React from "react";
import { useState } from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn, focusRing } from "@/lib/utils";
import { Slot } from "radix-ui";

const motion =
  "transition-[background-color,color,border-color,text-decoration-color,translate,scale] duration-120 ease-[cubic-bezier(0.2,0.8,0.2,1)] hover:duration-150 active:duration-90 motion-reduce:transition-none";

const press =
  "not-disabled:not-aria-disabled:active:translate-y-px not-disabled:not-aria-disabled:active:scale-[0.985]";

const rise =
  "motion-safe:pointer-fine:not-disabled:not-aria-disabled:hover:-translate-y-px";

const filled = cn("rounded-sm px-6", press, rise);

const secondary =
  "rounded-sm px-2 text-ink underline decoration-line-strong underline-offset-4 not-disabled:not-aria-disabled:hover:decoration-current";

const buttonVariants = cva(
  cn(
    "group/btn inline-flex shrink-0 items-center justify-center gap-2 font-semibold whitespace-nowrap select-none",
    focusRing,
    motion,
    "disabled:cursor-not-allowed disabled:opacity-45 aria-disabled:cursor-not-allowed aria-disabled:opacity-45 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-[15px]",
  ),
  {
    variants: {
      variant: {
        default: cn(
          filled,
          "bg-cobalt text-on-cobalt not-disabled:not-aria-disabled:hover:bg-cobalt-hover",
        ),
        destructive: cn(
          filled,
          "bg-error-ink text-paper not-disabled:not-aria-disabled:hover:bg-error-ink/90",
        ),
        outline: cn(secondary, press),
        secondary: cn(secondary, press),
        ghost: cn(
          "rounded-sm px-3 text-ink not-disabled:not-aria-disabled:hover:bg-accent",
          press,
        ),
        link: "text-cobalt underline decoration-cobalt/45 underline-offset-4 hover:decoration-current",
      },
      size: {
        default: "h-11 text-base",
        sm: "h-11 text-sm",
        lg: "h-12 text-base",
        icon: "size-11 px-0",
      },
    },
    compoundVariants: [
      { variant: ["default", "destructive"], size: "sm", className: "px-4" },
    ],
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  },
);

function ArrowGlyph({ className }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 12 12"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn(
        "-mr-0.5 size-3 shrink-0 overflow-visible motion-safe:transition-transform motion-safe:duration-150 motion-safe:pointer-fine:group-hover/btn:translate-x-[3px]",
        className,
      )}
    >
      <path d="M1 6h8" />
      <path d="M4.5 2.5 8 6l-3.5 3.5" />
    </svg>
  );
}

function Button({
  className,
  variant = "default",
  size = "default",
  asChild = false,
  disabled,
  onClick,
  onFocus,
  onBlur,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean;
  }) {
  const Comp = asChild ? Slot.Root : "button";
  const [focused, setFocused] = useState(false);
  // a disabled button drops the focus to the page, so it keeps it until the user moves on
  const holdsFocus = disabled && focused;

  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      data-size={size}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
      disabled={disabled && !holdsFocus}
      aria-disabled={holdsFocus || undefined}
      onClick={holdsFocus ? (event) => event.preventDefault() : onClick}
      onFocus={(event) => {
        setFocused(true);
        onFocus?.(event);
      }}
      onBlur={(event) => {
        setFocused(false);
        onBlur?.(event);
      }}
    />
  );
}

export { ArrowGlyph, Button, buttonVariants };
