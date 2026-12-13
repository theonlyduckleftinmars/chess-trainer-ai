import type { ReactNode } from "react";
import { ErrorMark } from "@/components/ErrorLine";
import { FormButton } from "@/components/FormButton";
import { errorText, notice } from "@/components/printStyles";
import type { ApiError } from "@/lib/api";
import { apiMessage } from "@/lib/apiMessages";
import { cn } from "@/lib/utils";

export function FailureNotice({
  error,
  message,
  onRetry,
  className,
  children,
}: {
  error: ApiError;
  message?: string;
  onRetry?: () => void;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <div
      role="alert"
      className={cn(
        notice,
        "grid justify-items-start gap-3 border-destructive text-sm",
        className,
      )}
    >
      <p className={errorText}>
        <ErrorMark />
        {message ?? apiMessage(error.code)}
      </p>
      {error.requestId && (
        <p className="text-muted-foreground">Request ID: {error.requestId}</p>
      )}
      {onRetry && (
        <FormButton variant="outline" onClick={onRetry}>
          Try again
        </FormButton>
      )}
      {children}
    </div>
  );
}
