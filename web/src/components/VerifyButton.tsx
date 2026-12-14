import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { ArrowGlyph } from "@/components/ui/button";
import { startLichessVerify } from "@/lib/endpoints";
import { leaveTo } from "@/lib/leave";
import { useUserMutation } from "@/lib/userMutation";

export function VerifyButton() {
  const start = useUserMutation({
    mutationFn: (_: void, owner) => startLichessVerify(owner),
    onSuccess: ({ authorize_url }) => leaveTo(authorize_url),
  });

  return (
    <div className="grid justify-items-start gap-3">
      <FormButton
        busy={start.isPending}
        busyLabel="Opening Lichess..."
        onClick={() => start.mutate()}
      >
        Verify with Lichess
        <ArrowGlyph />
      </FormButton>
      {start.error && <FailureNotice error={start.error} />}
    </div>
  );
}
