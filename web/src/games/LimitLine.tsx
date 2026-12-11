import { notice } from "@/components/printStyles";
import { apiMessage } from "@/lib/apiMessages";
import { REVIEW_LIMIT_REACHED } from "./useReview";

export function LimitLine({ reached }: { reached: boolean }) {
  return (
    <p role="status" className={reached ? notice : "sr-only"}>
      {reached ? apiMessage(REVIEW_LIMIT_REACHED) : ""}
    </p>
  );
}
