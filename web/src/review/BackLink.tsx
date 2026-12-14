import { Link } from "@tanstack/react-router";
import { ArrowLeft } from "lucide-react";
import { rowLink } from "@/components/printStyles";
import { cn } from "@/lib/utils";
import { ICON_STROKE } from "./styles";

export function BackLink({
  to = "/games",
  children = "Games",
  className,
}: {
  to?: "/games" | "/bot-games" | "/board-vision";
  children?: string;
  className?: string;
}) {
  return (
    <Link
      to={to}
      activeOptions={{ exact: true }}
      className={cn(rowLink, "gap-2 no-underline hover:underline", className)}
    >
      <ArrowLeft
        aria-hidden="true"
        className="size-5"
        strokeWidth={ICON_STROKE}
      />
      {children}
    </Link>
  );
}
