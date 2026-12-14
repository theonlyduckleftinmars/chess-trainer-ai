import type { ReactNode } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { notice } from "@/components/printStyles";
import { ApiError } from "@/lib/api";
import { VERIFIED, type LichessResult } from "./lichessReturn";

export function VerifyResult({
  result,
  children,
}: {
  result: LichessResult;
  children?: ReactNode;
}) {
  if (result.code !== VERIFIED) {
    return (
      <FailureNotice error={new ApiError(result.code, result.requestId)} />
    );
  }
  return (
    <p role="status" className={notice}>
      Your Lichess account is verified.
      {children}
    </p>
  );
}
