import { useId } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { explanationFallbackMessage } from "@/lib/apiMessages";
import type { FlaggedMove } from "@/lib/endpoints";
import { useExplain } from "./useExplain";

export const AI_LABEL =
  "Written by an AI model. Its moves, squares and numbers were checked. Its wording was not.";

export const AI_SENDS =
  "Explaining sends this move's facts (moves, squares and percentages, with no name or account) to an outside AI service.";

function Answer({ text }: { text: string }) {
  return (
    <div className="grid gap-1 border-t pt-3">
      <p className="wrap-anywhere">{text}</p>
      <p className="text-sm text-muted-foreground">{AI_LABEL}</p>
    </div>
  );
}

export function Explain({
  gameId,
  mistake,
  available,
}: {
  gameId: string;
  mistake: FlaggedMove;
  available: boolean;
}) {
  const ask = useExplain(gameId, mistake.half_move);
  const sendsId = useId();
  const stored = mistake.llm_explanation;
  const fallback =
    ask.data?.source === "template"
      ? explanationFallbackMessage(ask.data.reason)
      : null;

  if (!available && stored === null) return null;
  return (
    <>
      <div aria-live="polite" className="grid justify-items-start gap-3">
        {stored !== null ? (
          <Answer text={stored} />
        ) : (
          <>
            <FormButton
              variant="outline"
              className="focus-visible:ring-offset-paper"
              aria-describedby={sendsId}
              busy={ask.isPending}
              onClick={() => ask.mutate()}
            >
              Explain in plain words
            </FormButton>
            <p id={sendsId} className="text-sm text-muted-foreground">
              {AI_SENDS}
            </p>
            {fallback && <p className="text-sm">{fallback}</p>}
          </>
        )}
      </div>
      {ask.error && <FailureNotice error={ask.error} />}
    </>
  );
}
