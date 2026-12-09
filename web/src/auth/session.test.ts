import { QueryClient } from "@tanstack/react-query";
import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import {
  otherSession,
  session,
  storeSession,
  thirdSession,
} from "@/test/helpers";
import { auth, storageKey } from "./client";
import {
  adoptStoredUser,
  currentUserId,
  isSignedIn,
  signOutHere,
  useUserEmail,
  useUserId,
  watchSession,
} from "./session";

let queryClient: QueryClient;
let emit: (event: AuthChangeEvent, current: Session | null) => void;

function cached() {
  return queryClient.getQueryData(["games"]);
}

function emitStored(event: AuthChangeEvent, current: Session | null) {
  storeSession(current);
  emit(event, current);
}

function storageEvent(key: string | null = storageKey) {
  window.dispatchEvent(new StorageEvent("storage", { key }));
}

beforeEach(() => {
  queryClient = new QueryClient();
  vi.mocked(auth.onAuthStateChange).mockImplementation((callback) => {
    emit = (event, current) => void callback(event, current);
    return { data: { subscription: { unsubscribe: vi.fn() } } } as never;
  });
  void watchSession(queryClient);
  emitStored("INITIAL_SESSION", session);
  queryClient.setQueryData(["games"], "user-1 games");
});

test("watchSession answers once the first event has arrived", async () => {
  const known = watchSession(queryClient);
  let answered = false;
  void known.then(() => (answered = true));
  await Promise.resolve();
  expect(answered).toBe(false);

  emitStored("INITIAL_SESSION", session);

  await known;
});

test("keeps the cache and the page while the same user refreshes or signs in again", () => {
  const renders = vi.fn();
  renderHook(() => renders(useUserId()));
  const before = renders.mock.calls.length;

  emitStored("TOKEN_REFRESHED", { ...session, access_token: "refreshed" });
  emitStored("SIGNED_IN", session);
  emitStored("USER_UPDATED", session);

  expect(cached()).toBe("user-1 games");
  expect(renders).toHaveBeenCalledTimes(before);
});

test("clears the cache when the user signs out", () => {
  emitStored("SIGNED_OUT", null);

  expect(cached()).toBeUndefined();
});

test("clears the cache when another tab signs in as a different user", () => {
  emitStored("SIGNED_IN", otherSession);

  expect(cached()).toBeUndefined();
});

test("does not clear data fetched after signing out again", () => {
  emitStored("SIGNED_OUT", null);
  queryClient.setQueryData(["games"], "fetched later");
  emitStored("SIGNED_OUT", null);

  expect(cached()).toBe("fetched later");
});

test("knows who is signed in from storage, without asking auth-js", () => {
  expect(currentUserId()).toBe("user-1");
  expect(isSignedIn()).toBe(true);

  emitStored("SIGNED_OUT", null);

  expect(currentUserId()).toBeNull();
  expect(isSignedIn()).toBe(false);
  expect(auth.getSession).not.toHaveBeenCalled();
});

test("a component reading the user changes at once", () => {
  const { result } = renderHook(() => ({
    id: useUserId(),
    email: useUserEmail(),
  }));
  expect(result.current).toEqual({ id: "user-1", email: "owner@example.com" });

  act(() => emitStored("SIGNED_IN", otherSession));
  expect(result.current).toEqual({ id: "user-2", email: "other@example.com" });

  act(() => emitStored("SIGNED_OUT", null));
  expect(result.current).toEqual({ id: null, email: undefined });
});

describe.each([
  ["a sign-in", null, session, "SIGNED_IN"],
  ["a switch", session, otherSession, "SIGNED_IN"],
  ["a sign-out", session, null, "SIGNED_OUT"],
] as const)(
  "when another tab's message about %s beats its storage write",
  (_name, from, to, event) => {
    beforeEach(() => {
      emitStored(from ? "SIGNED_IN" : "SIGNED_OUT", from);
    });

    test("nobody is shown and the old data is gone until storage catches up", () => {
      queryClient.setQueryData(["games"], "old data");
      const { result } = renderHook(() => useUserId());

      act(() => emit(event, to));

      expect(currentUserId()).toBeUndefined();
      expect(result.current).toBeUndefined();
      expect(cached()).toBeUndefined();
    });

    test("changing ends on the storage event, with the new user", () => {
      emit(event, to);

      storeSession(to);
      storageEvent();

      expect(currentUserId()).toBe(to?.user.id ?? null);
    });

    test("changing ends on the next message when storage was already there", () => {
      emit(event, to);

      storeSession(to);
      emit(event, to);

      expect(currentUserId()).toBe(to?.user.id ?? null);
    });
  },
);

describe("storage events and stored values", () => {
  test("a storage event adopts a switch whose message never arrives", () => {
    storeSession(otherSession);

    storageEvent();

    expect(currentUserId()).toBe("user-2");
    expect(cached()).toBeUndefined();
  });

  test("a storage event adopts a storage that was cleared", () => {
    localStorage.clear();

    storageEvent(null);

    expect(currentUserId()).toBeNull();
  });

  test("a storage event for another key changes nothing", () => {
    storeSession(otherSession);

    storageEvent("something-else");

    expect(currentUserId()).toBe("user-1");
  });

  test.each([
    ["not JSON", "{"],
    ["not an object", "[]"],
    ["a session without a user", JSON.stringify({ access_token: "a" })],
    ["a user without an ID", JSON.stringify({ user: { email: "a@b.c" } })],
    ["an empty value", ""],
  ])("a stored value that is %s counts as signed out", (_name, value) => {
    localStorage.setItem(storageKey, value);

    storageEvent();

    expect(currentUserId()).toBeNull();
  });

  test("a stored user whose email is not text still counts as signed in", () => {
    localStorage.setItem(
      storageKey,
      JSON.stringify({ user: { id: "user-3", email: 5 } }),
    );

    storageEvent();

    expect(currentUserId()).toBe("user-3");
  });

  test("the startup event shows the stored user even when it carries nobody", () => {
    emitStored("SIGNED_OUT", null);
    storeSession(session);

    emit("INITIAL_SESSION", null);

    expect(currentUserId()).toBe("user-1");
  });
});

describe("adoptStoredUser, for a change this tab never heard about", () => {
  test("shows the user that storage holds", () => {
    storeSession(otherSession);

    adoptStoredUser();

    expect(currentUserId()).toBe("user-2");
  });

  test("does nothing while a message waits for storage, so the old user does not come back", () => {
    emit("SIGNED_IN", otherSession);

    adoptStoredUser();

    expect(currentUserId()).toBeUndefined();
  });
});

test("signOutHere is done when this device has no user, even if the server never answers", async () => {
  vi.mocked(auth.signOut).mockImplementation(() => {
    emitStored("SIGNED_OUT", null);
    return new Promise(() => undefined);
  });

  expect(await signOutHere()).toBe(true);
  expect(auth.signOut).toHaveBeenCalledWith({ scope: "local" });
});

test("signOutHere says so when the user is still there after the call ends", async () => {
  vi.mocked(auth.signOut).mockResolvedValue({
    error: new Error("storage is broken") as never,
  });

  expect(await signOutHere()).toBe(false);
});

describe("when another tab's change never settles in storage", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  test("a message naming a user storage does not hold shows whoever it holds after 2 seconds", () => {
    storeSession(thirdSession);

    emit("SIGNED_IN", otherSession);

    expect(currentUserId()).toBeUndefined();
    vi.advanceTimersByTime(1999);
    expect(currentUserId()).toBeUndefined();
    vi.advanceTimersByTime(1);
    expect(currentUserId()).toBe("user-3");
    expect(cached()).toBeUndefined();
  });

  test("two users signing in at once, with the last message naming the one that lost, end on the one storage holds", () => {
    emit("SIGNED_IN", thirdSession);
    emit("SIGNED_IN", otherSession);
    storeSession(thirdSession);
    storageEvent();

    expect(currentUserId()).toBeUndefined();
    vi.advanceTimersByTime(2000);

    expect(currentUserId()).toBe("user-3");
  });

  test("a late refresh message after this tab's own sign-out ends signed out", () => {
    emitStored("SIGNED_OUT", null);

    emit("TOKEN_REFRESHED", session);

    expect(currentUserId()).toBeUndefined();
    vi.advanceTimersByTime(2000);
    expect(currentUserId()).toBeNull();
  });

  test("a newer message restarts the wait, so the timer never shows a user it replaced", () => {
    emit("SIGNED_IN", otherSession);
    vi.advanceTimersByTime(1900);
    emit("SIGNED_IN", thirdSession);

    vi.advanceTimersByTime(200);

    expect(currentUserId()).toBeUndefined();
    storeSession(thirdSession);
    storageEvent();
    expect(currentUserId()).toBe("user-3");
    vi.advanceTimersByTime(5000);
    expect(currentUserId()).toBe("user-3");
  });

  test("storage catching up inside the wait ends it for good", () => {
    emit("SIGNED_IN", otherSession);
    vi.advanceTimersByTime(1000);

    storeSession(otherSession);
    storageEvent();
    storeSession(thirdSession);
    vi.advanceTimersByTime(5000);

    expect(currentUserId()).toBe("user-2");
  });

  test("a message that storage already backs needs no wait", () => {
    storeSession(otherSession);

    emit("SIGNED_IN", otherSession);

    expect(currentUserId()).toBe("user-2");
    storeSession(thirdSession);
    vi.advanceTimersByTime(5000);
    expect(currentUserId()).toBe("user-2");
  });

  test("an empty storage after the wait counts as signed out", () => {
    emit("SIGNED_IN", otherSession);
    localStorage.clear();

    vi.advanceTimersByTime(2000);

    expect(currentUserId()).toBeNull();
  });
});
