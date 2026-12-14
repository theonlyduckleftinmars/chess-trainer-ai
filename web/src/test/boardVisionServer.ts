import type { BoardVisionAnswers } from "@/lib/endpoints";
import { type BoardVisionStore } from "./boardVisionStore";
import { reply } from "./fakeServer";

export function boardVisionHandlers(store: BoardVisionStore) {
  return {
    "GET /board-vision/progress": () => reply(store.view()),
    "POST /board-vision/answers": (call: { body: unknown }) =>
      reply(store.answer(call.body as BoardVisionAnswers)),
  };
}
