import { useLayoutEffect, useRef, type ReactNode } from "react";
import { sectionTitle } from "@/components/printStyles";
import { cn } from "@/lib/utils";

export function Stage({
  focus,
  preventScroll = false,
  level: Level = "h2",
  id,
  className,
  children,
}: {
  focus: boolean;
  preventScroll?: boolean;
  level?: "h2" | "h3";
  id?: string;
  className?: string;
  children: ReactNode;
}) {
  const heading = useRef<HTMLHeadingElement>(null);

  useLayoutEffect(() => {
    if (!focus) return;
    if (preventScroll) heading.current?.focus({ preventScroll });
    else heading.current?.focus();
  }, [focus]);

  return (
    <Level
      ref={heading}
      id={id}
      tabIndex={-1}
      className={cn(sectionTitle, "outline-none", className)}
    >
      {children}
    </Level>
  );
}
