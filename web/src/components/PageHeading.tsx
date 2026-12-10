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
      className="mb-6 text-[1.75rem] leading-[1.1] font-[750] tracking-[-0.015em] text-balance outline-none font-stretch-[80%] sm:text-4xl"
    >
      {children}
    </h1>
  );
}
