import { useEffect, useRef } from "react";
import { APP_NAME } from "@/lib/appName";

export function PageHeading({
  children,
  title = `${children} | ${APP_NAME}`,
}: {
  children: string;
  title?: string;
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
      className="mb-4 text-2xl font-semibold outline-none"
    >
      {children}
    </h1>
  );
}
