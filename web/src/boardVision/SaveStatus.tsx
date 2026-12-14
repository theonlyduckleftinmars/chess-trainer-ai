import { useMutationState } from "@tanstack/react-query";
import { FailureNotice } from "@/components/FailureNotice";
import { notice } from "@/components/printStyles";
import { apiMessage } from "@/lib/apiMessages";
import { SAVE_KEY } from "./saving";

export function SaveStatus({ showSaved = false }: { showSaved?: boolean }) {
  const saves = useMutationState({
    filters: { mutationKey: SAVE_KEY },
    select: (mutation) => mutation.state,
  });
  const waiting = saves.filter((save) => save.status === "pending");
  if (waiting.some((save) => save.failureCount > 0)) {
    return (
      <p role="status" className={notice}>
        Not saved yet, retrying.
      </p>
    );
  }
  if (waiting.length > 0) {
    return (
      <p role="status" className="text-small text-muted">
        Saving your progress...
      </p>
    );
  }
  const last = saves.at(-1);
  if (last?.status === "error" && last.error) {
    return (
      <FailureNotice
        error={last.error}
        message={`Couldn't save this session. ${apiMessage(last.error.code)}`}
      />
    );
  }
  if (last?.status === "success" && showSaved) {
    return (
      <p role="status" className="text-small text-muted">
        Progress saved.
      </p>
    );
  }
  return null;
}
