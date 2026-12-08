import { QueryClient } from "@tanstack/react-query";
import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { otherSession, session } from "@/test/helpers";
import { auth } from "./client";
import {
  currentUserId,
  isSignedIn,
  signOutHere,
  useUserId,
  watchSession,
} from "./session";

let queryClient: QueryClient;
let emit: (event: AuthChangeEvent, current: Session | null) => void;

function cached() {
  return queryClient.getQueryData(["games"]);
}

beforeEach(() => {
  queryClient = new QueryClient();
  vi.mocked(auth.onAuthStateChange).mockImplementation((callback) => {
    emit = (event, current) => void callback(event, current);
    return { data: { subscription: { unsubscribe: vi.fn() } } } as never;
  });
  void watchSession(queryClient);
  emit("INITIAL_SESSION", session);
  queryClient.setQueryData(["games"], "user-1 games");
});

test("watchSession answers once the first event has arrived", async () => {
  const known = watchSession(queryClient);
  let answered = false;
  void known.then(() => (answered = true));
  await Promise.resolve();
  expect(answered).toBe(false);

  emit("INITIAL_SESSION", session);

  await known;
});

test("keeps the cache while the same user refreshes or signs in again", () => {
  emit("TOKEN_REFRESHED", session);
  emit("SIGNED_IN", session);
  emit("USER_UPDATED", session);

  expect(cached()).toBe("user-1 games");
});

test("clears the cache when the user signs out", () => {
  emit("SIGNED_OUT", null);

  expect(cached()).toBeUndefined();
});

test("clears the cache when another tab signs in as a different user", () => {
  emit("SIGNED_IN", otherSession);

  expect(cached()).toBeUndefined();
});

test("does not clear data fetched after signing out again", () => {
  emit("SIGNED_OUT", null);
  queryClient.setQueryData(["games"], "fetched later");
  emit("SIGNED_OUT", null);

  expect(cached()).toBe("fetched later");
});

test("knows who is signed in from the events, without asking auth-js", () => {
  expect(currentUserId()).toBe("user-1");
  expect(isSignedIn()).toBe(true);

  emit("SIGNED_OUT", null);

  expect(currentUserId()).toBeNull();
  expect(isSignedIn()).toBe(false);
  expect(auth.getSession).not.toHaveBeenCalled();
});

test("a component reading the user changes at once", () => {
  const { result } = renderHook(() => useUserId());
  expect(result.current).toBe("user-1");

  act(() => emit("SIGNED_IN", otherSession));
  expect(result.current).toBe("user-2");

  act(() => emit("SIGNED_OUT", null));
  expect(result.current).toBeNull();
});

test("signOutHere is done when this device has no user, even if the server never answers", async () => {
  vi.mocked(auth.signOut).mockImplementation(() => {
    emit("SIGNED_OUT", null);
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
