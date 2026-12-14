import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ReadFailure } from "@/components/ReadFailure";
import { RowsSkeleton } from "@/components/Skeletons";
import { progressQuery } from "./useBoardVisionProgress";

export function ProgressGate({ children }: { children: ReactNode }) {
  const progress = useQuery(progressQuery);
  if (progress.data) return children;
  if (progress.isError) {
    return (
      <ReadFailure
        error={progress.error}
        retry={() => void progress.refetch()}
      />
    );
  }
  return (
    <div className="grid gap-3">
      <p role="status" className="text-muted">
        Loading your progress...
      </p>
      <RowsSkeleton />
    </div>
  );
}
