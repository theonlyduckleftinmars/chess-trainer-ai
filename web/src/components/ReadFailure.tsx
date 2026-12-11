import { FailureNotice } from "@/components/FailureNotice";
import type { ApiError } from "@/lib/api";

const RATE_LIMITED = "rate_limited";

export function ReadFailure({
  error,
  retry,
}: {
  error: ApiError;
  retry: () => void;
}) {
  return error.code === RATE_LIMITED ? (
    <FailureNotice
      error={error}
      message="You've asked for this too often. Try again in a minute."
    />
  ) : (
    <FailureNotice error={error} onRetry={retry} />
  );
}
