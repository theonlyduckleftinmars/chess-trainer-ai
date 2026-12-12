export const ANSWER_ID = "puzzle-answer";
export const RESULT_ID = "puzzle-result";

export function settleScroll() {
  const heading = document.getElementById(ANSWER_ID);
  if (!heading || document.activeElement !== heading) return;
  for (const target of [document.getElementById(RESULT_ID), heading]) {
    target?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
}
