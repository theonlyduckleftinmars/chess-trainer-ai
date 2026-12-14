import type { ComponentProps, HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

type Box = "div" | "section" | "article" | "li";

export function Card({
  as: Tag = "div",
  className,
  ...props
}: HTMLAttributes<HTMLElement> & { as?: Box }) {
  return (
    <Tag
      data-slot="card"
      className={cn(
        "rounded-lg border border-card-border bg-paper p-6",
        className,
      )}
      {...props}
    />
  );
}

export function CardInset({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      data-slot="card-inset"
      className={cn("rounded-sm bg-ground px-3 py-2", className)}
      {...props}
    />
  );
}
