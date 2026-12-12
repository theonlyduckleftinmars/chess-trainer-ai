import type { ReactNode } from "react";
import { sectionHead, sectionTitle } from "@/components/printStyles";
import { cn } from "@/lib/utils";

export function EmptyState({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className={cn(sectionHead, "grid justify-items-start gap-2")}>
      <h2 className={sectionTitle}>{title}</h2>
      {children}
    </div>
  );
}
