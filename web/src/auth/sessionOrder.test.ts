import { QueryClient } from "@tanstack/react-query";
import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import {
  otherSession,
  session,
  storeSession,
  thirdSession,
} from "@/test/helpers";
import { auth, storageKey } from "./client";
import { currentUserId, watchSession } from "./session";

type Write = Session | null;

let emit: (event: AuthChangeEvent, current: Session | null) => void;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  vi.mocked(auth.onAuthStateChange).mockImplementation((callback) => {
    emit = (event, current) => void callback(event, current);
    return { data: { subscription: { unsubscribe: vi.fn() } } } as never;
  });
  void watchSession(new QueryClient());
  storeSession(session);
  emit("INITIAL_SESSION", session);
});

afterEach(() => {
  vi.useRealTimers();
});

function interleavings(first: string[], second: string[]): string[][] {
  if (first.length === 0) return [second];
  if (second.length === 0) return [first];
  return [
    ...interleavings(first.slice(1), second).map((rest) => [first[0], ...rest]),
    ...interleavings(first, second.slice(1)).map((rest) => [
      second[0],
      ...rest,
    ]),
  ];
}

function ordersOf(writes: number[], messages: number[]) {
  const [first, second] = writes;
  const storageOrders = [
    [`write ${first}`, `event ${first}`, `write ${second}`, `event ${second}`],
    [`write ${first}`, `write ${second}`, `event ${first}`, `event ${second}`],
  ];
  return storageOrders.flatMap((storage) =>
    interleavings(
      storage,
      messages.map((i) => `message ${i}`),
    ),
  );
}

function messageFor(before: Write, after: Write): AuthChangeEvent {
  if (after === null) return "SIGNED_OUT";
  return before?.user.id === after.user.id ? "TOKEN_REFRESHED" : "SIGNED_IN";
}

function idOf(state: Write) {
  return state?.user.id ?? null;
}

function play(
  states: Write[],
  order: string[],
  previous: (i: number) => Write,
) {
  let stored = idOf(states[0]);
  let announced: string | null | undefined;
  for (const step of order) {
    const [kind, number] = step.split(" ");
    const i = Number(number);
    const before = currentUserId();
    if (kind === "write") {
      storeSession(states[i]);
      stored = idOf(states[i]);
      expect(currentUserId(), step).toBe(before);
    } else if (kind === "event") {
      window.dispatchEvent(new StorageEvent("storage", { key: storageKey }));
      const waiting = before === undefined && stored !== announced;
      expect(currentUserId(), step).toBe(waiting ? undefined : stored);
    } else {
      emit(messageFor(previous(i), states[i]), states[i]);
      announced = idOf(states[i]);
      expect(currentUserId(), step).toBe(
        stored === announced ? stored : undefined,
      );
    }
  }
  return stored;
}

const refreshedA = { ...session, access_token: "refreshed" };
const againA = { ...session, access_token: "again" };

describe.each([
  ["A refreshes, then B signs in", [refreshedA, otherSession]],
  ["A signs out, then B signs in", [null, otherSession]],
  ["B signs in, then signs out", [otherSession, null]],
  ["A to B to A", [otherSession, againA]],
] as const)("one other tab: %s", (_name, writes) => {
  const states: Write[] = [session, ...writes];

  test.each(ordersOf([1, 2], [1, 2]).map((order) => order.join(", ")))(
    "%s: only the user storage holds or nobody is shown, and the tab ends on the last stored user",
    (order) => {
      const stored = play(states, order.split(", "), (i) => states[i - 1]);

      expect(currentUserId()).toBe(stored);
    },
  );
});

describe.each([
  ["B's write and message come first", [1, 2], [1, 2]],
  ["B's write comes first, C's message first", [1, 2], [2, 1]],
  ["C's write comes first, B's message first", [2, 1], [1, 2]],
  ["C's write and message come first", [2, 1], [2, 1]],
] as const)("two other tabs sign in at once: %s", (_name, writes, messages) => {
  const states: Write[] = [session, otherSession, thirdSession];

  test.each(
    ordersOf([...writes], [...messages]).map((order) => order.join(", ")),
  )(
    "%s: only the user storage holds or nobody is shown, and 2 seconds after the last message the tab shows the last stored user",
    (order) => {
      const stored = play(states, order.split(", "), () => null);

      vi.advanceTimersByTime(2000);

      expect(currentUserId()).toBe(stored);
      expect(stored).toBe(idOf(states[writes[1]]));
    },
  );
});
