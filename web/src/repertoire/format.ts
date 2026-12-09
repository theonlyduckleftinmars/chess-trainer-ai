import { moveNumber } from "@/review/labels";

export const percent = (ratio: number) => `${Math.round(ratio * 100)}%`;

export const exitMove = (averagePly: number) =>
  String(moveNumber(Math.round(averagePly)));
