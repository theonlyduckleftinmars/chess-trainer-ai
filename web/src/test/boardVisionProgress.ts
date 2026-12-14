import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import { act } from "@testing-library/react";
import { vi } from "vitest";
import { auth } from "@/auth/client";
import { watchSession } from "@/auth/session";
import { createQueryClient } from "@/lib/queryClient";
import {
  dayNumber,
  itemsOf,
  newProgress,
  SQUARES,
  STEP_IDS,
  type Item,
  type MasteryState,
  type Progress,
  type SessionId,
  type StepId,
} from "@/boardVision/mastery";
import { PROGRESS_KEY } from "@/boardVision/useBoardVisionProgress";
import { getQueryClient, refusal, session, storeSession } from "./helpers";

export const today = () => dayNumber(new Date());

export function item(state: MasteryState, due = 0): Item {
  const run = state === "known" || state === "mastered" ? 3 : 1;
  return {
    state,
    run,
    runDays: state === "mastered" ? 2 : 1,
    lastDay: state === "mastered" ? 2 : 1,
    due,
  };
}

export function allMastered(id: StepId): Record<string, Item> {
  return Object.fromEntries(
    itemsOf(id).map((key) => [key, item("mastered", today() + 14)]),
  );
}

export function squares(
  counts: Partial<Record<MasteryState, number>>,
  due: readonly string[] = [],
): Record<string, Item> {
  const order: MasteryState[] = ["mastered", "known", "learning"];
  const table: Record<string, Item> = {};
  let at = 0;
  for (const state of order) {
    for (let n = 0; n < (counts[state] ?? 0); n += 1) {
      const square = SQUARES[at++]!;
      table[square] = item(state, due.includes(square) ? today() : today() + 5);
    }
  }
  return table;
}

export function progressWith(
  steps: Partial<Record<StepId, Record<string, Item>>>,
  checkIn = 21,
): Progress {
  const fresh = newProgress(today());
  return {
    checkAt: today() + checkIn,
    steps: Object.fromEntries(
      STEP_IDS.map((id) => [id, { ...fresh.steps[id], ...steps[id] }]),
    ) as Progress["steps"],
  };
}

export function unlocking(id: SessionId): Progress {
  const at = STEP_IDS.findIndex((stepId) => stepId === id);
  const before = at < 0 ? STEP_IDS : STEP_IDS.slice(0, at);
  return progressWith(
    Object.fromEntries(before.map((stepId) => [stepId, allMastered(stepId)])),
    id === "check" ? 0 : 21,
  );
}

export function showProgress(progress: Progress) {
  act(() => {
    getQueryClient().setQueryData(PROGRESS_KEY, progress);
  });
}

type Announce = (event: AuthChangeEvent, current: Session | null) => void;

export async function signedInClient() {
  const client = createQueryClient();
  let announce: Announce = () => undefined;
  vi.mocked(auth.getSession).mockResolvedValue({
    data: { session },
    error: null,
  } as never);
  vi.mocked(auth.refreshSession).mockResolvedValue({
    data: { user: null, session: null },
    error: refusal("refresh_token_not_found"),
  });
  vi.mocked(auth.onAuthStateChange).mockImplementation((callback) => {
    announce = callback as Announce;
    void callback("INITIAL_SESSION", session);
    return { data: { subscription: { unsubscribe: vi.fn() } } } as never;
  });
  storeSession(session);
  await watchSession(client);
  return {
    client,
    signOut() {
      vi.mocked(auth.getSession).mockResolvedValue({
        data: { session: null },
        error: null,
      } as never);
      storeSession(null);
      announce("SIGNED_OUT", null);
    },
    switchTo(next: Session) {
      vi.mocked(auth.getSession).mockResolvedValue({
        data: { session: next },
        error: null,
      } as never);
      storeSession(next);
      announce("SIGNED_IN", next);
    },
  };
}
