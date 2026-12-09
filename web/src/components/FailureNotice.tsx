import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api";
import { apiMessage } from "@/lib/apiMessages";

export function FailureNotice({
  error,
  message,
  onRetry,
  children,
}: {
  error: ApiError;
  message?: string;
  onRetry?: () => void;
  children?: ReactNode;
}) {
  return (
    <div role="alert" className="grid justify-items-start gap-2 text-sm">
      <p className="text-destructive">{message ?? apiMessage(error.code)}</p>
      {error.requestId && (
        <p className="text-muted-foreground">Request ID: {error.requestId}</p>
      )}
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          Try again
        </Button>
      )}
      {children}
    </div>
  );
}
