import { useEffect, useRef } from "react";
import { APP_NAME } from "@/lib/appName";
import { cn } from "@/lib/utils";

export function PageHeading({
  children,
  title = `${children} | ${APP_NAME}`,
  className,
}: {
  children: string;
  title?: string;
  className?: string;
}) {
  const ref = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    document.title = title;
    ref.current?.focus();
  }, [title]);

  return (
    <h1
      ref={ref}
      tabIndex={-1}
      className={cn("mb-8 text-headline text-balance outline-none", className)}
    >
      {children}
    </h1>
  );
}
