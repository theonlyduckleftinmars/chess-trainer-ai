import { QueryClient } from "@tanstack/react-query";
import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import { beforeEach, expect, test, vi } from "vitest";
import { session } from "@/test/helpers";
import { auth } from "./client";
import { clearCacheOnUserChange, isSignedIn } from "./session";

const otherSession: Session = {
  ...session,
  user: { ...session.user, id: "user-2" },
};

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
  clearCacheOnUserChange(queryClient);
  emit("INITIAL_SESSION", session);
  queryClient.setQueryData(["games"], "user-1 games");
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

test("isSignedIn reads the stored session", async () => {
  vi.mocked(auth.getSession).mockResolvedValueOnce({
    data: { session },
    error: null,
  });
  vi.mocked(auth.getSession).mockResolvedValueOnce({
    data: { session: null },
    error: null,
  });

  expect(await isSignedIn()).toBe(true);
  expect(await isSignedIn()).toBe(false);
});
