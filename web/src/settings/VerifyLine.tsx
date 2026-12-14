import { Check } from "lucide-react";
import { VerifyButton } from "@/components/VerifyButton";
import { needsVerifying, type Account } from "@/lib/endpoints";

export function VerifyLine({ account }: { account: Account }) {
  if (!needsVerifying(account)) {
    return (
      <p className="flex min-h-11 items-center gap-2 font-medium">
        <Check aria-hidden="true" className="size-[15px] shrink-0" />
        Verified
      </p>
    );
  }
  return (
    <div className="grid justify-items-start gap-2 py-2">
      <p>Not verified, so syncing is paused.</p>
      <VerifyButton />
    </div>
  );
}
