import type { ComponentProps } from "react";
import { FailureNotice } from "@/components/FailureNotice";
import { notice } from "./styles";

export function Failure(props: ComponentProps<typeof FailureNotice>) {
  return (
    <div className={notice}>
      <FailureNotice {...props} />
    </div>
  );
}
