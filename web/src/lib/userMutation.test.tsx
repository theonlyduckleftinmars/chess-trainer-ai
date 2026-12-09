import {
  onlineManager,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import { auth } from "@/auth/client";
import { currentUserId, watchSession } from "@/auth/session";
import { otherSession, session, storeSession } from "@/test/helpers";
import { ApiError, assertShown } from "./api";
import { useUserMutation } from "./userMutation";

let queryClient: QueryClient;
let emit: (event: AuthChangeEvent, current: Session | null) => void;

function wrapper({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}

function change(event: AuthChangeEvent, current: Session | null) {
  storeSession(current);
  act(() => emit(event, current));
}

function gate() {
  let open = () => {};
  const opened = new Promise<void>((resolve) => (open = resolve));
  return { opened, open };
}

function settle() {
  return new Promise((resolve) => setTimeout(resolve, 30));
}

function mutation(options: {
  mutationFn: (variables: string, owner: string) => Promise<string>;
  onSuccess?: (data: string, variables: string) => unknown;
  onSettled?: () => unknown;
}) {
  return renderHook(() => useUserMutation(options), { wrapper });
}

beforeEach(() => {
  queryClient = new QueryClient();
  vi.mocked(auth.onAuthStateChange).mockImplementation((callback) => {
    emit = (event, current) => void callback(event, current);
    return { data: { subscription: { unsubscribe: vi.fn() } } } as never;
  });
  void watchSession(queryClient);
  change("INITIAL_SESSION", session);
});

test("runs for the user shown when it starts, then reports the answer and the end", async () => {
  const steps: string[] = [];
  const { result } = mutation({
    mutationFn: async (variables, owner) => `${variables} for ${owner}`,
    onSuccess: (data, variables) => steps.push(`success ${data} ${variables}`),
    onSettled: () => steps.push("settled"),
  });

  act(() => result.current.mutate("link"));

  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(result.current.data).toBe("link for user-1");
  expect(steps).toEqual(["success link for user-1 link", "settled"]);
});

test("a failure skips onSuccess, still ends with onSettled and keeps the error", async () => {
  const onSuccess = vi.fn();
  const onSettled = vi.fn();
  const { result } = mutation({
    mutationFn: () => Promise.reject(new ApiError("not_found")),
    onSuccess,
    onSettled,
  });

  act(() => result.current.mutate("x"));

  await waitFor(() => expect(result.current.isError).toBe(true));
  expect(result.current.error).toMatchObject({ code: "not_found" });
  expect(onSuccess).not.toHaveBeenCalled();
  expect(onSettled).toHaveBeenCalledTimes(1);
});

test("when someone else is shown by the time the answer lands, nothing after it runs", async () => {
  const answer = gate();
  const onSuccess = vi.fn();
  const onSettled = vi.fn();
  const { result } = mutation({
    mutationFn: async () => {
      await answer.opened;
      return "answer";
    },
    onSuccess,
    onSettled,
  });
  await act(async () => result.current.mutate("x"));

  change("SIGNED_IN", otherSession);
  answer.open();

  await settle();
  expect(currentUserId()).toBe("user-2");
  expect(onSuccess).not.toHaveBeenCalled();
  expect(onSettled).not.toHaveBeenCalled();
});

test("a later step of the action refuses once someone else is shown", async () => {
  const answer = gate();
  const laterStep = vi.fn();
  let refusal: unknown;
  const { result } = mutation({
    mutationFn: async (_variables, owner) => {
      await answer.opened;
      try {
        assertShown(owner);
      } catch (error) {
        refusal = error;
        throw error;
      }
      laterStep();
      return "done";
    },
  });
  await act(async () => result.current.mutate("x"));

  change("SIGNED_IN", otherSession);
  answer.open();

  await settle();
  expect(refusal).toMatchObject({ code: "unauthorized" });
  expect(laterStep).not.toHaveBeenCalled();
});

test("a later step refuses when storage already holds someone else but this tab has not heard", async () => {
  const answer = gate();
  const laterStep = vi.fn();
  const { result } = mutation({
    mutationFn: async (_variables, owner) => {
      await answer.opened;
      assertShown(owner);
      laterStep();
      return "done";
    },
  });
  await act(async () => result.current.mutate("x"));

  storeSession(otherSession);
  answer.open();

  await settle();
  expect(laterStep).not.toHaveBeenCalled();
  expect(currentUserId()).toBe("user-2");
});

test("a second call while one runs is ignored, and the next one runs after it ends", async () => {
  const answer = gate();
  const mutationFn = vi.fn(async (variables: string) => {
    await answer.opened;
    return variables;
  });
  const { result } = mutation({ mutationFn });

  act(() => {
    result.current.mutate("first");
    result.current.mutate("second");
  });
  answer.open();

  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(mutationFn).toHaveBeenCalledTimes(1);
  expect(result.current.data).toBe("first");
  act(() => result.current.mutate("third"));
  await waitFor(() => expect(result.current.data).toBe("third"));
  expect(mutationFn).toHaveBeenCalledTimes(2);
});

test("with nobody signed in it fails as unauthorized without running", async () => {
  change("SIGNED_OUT", null);
  const mutationFn = vi.fn(async () => "x");
  const { result } = mutation({ mutationFn });

  act(() => result.current.mutate("x"));

  await waitFor(() => expect(result.current.isError).toBe(true));
  expect(result.current.error).toMatchObject({ code: "unauthorized" });
  expect(mutationFn).not.toHaveBeenCalled();
});

test("while another tab's change waits for storage it fails as unauthorized without running", async () => {
  emit("SIGNED_IN", otherSession);
  const mutationFn = vi.fn(async () => "x");
  const { result } = mutation({ mutationFn });

  act(() => result.current.mutate("x"));

  await waitFor(() => expect(result.current.isError).toBe(true));
  expect(mutationFn).not.toHaveBeenCalled();
});

test("starts at once even when the browser says it is offline", async () => {
  onlineManager.setOnline(false);
  try {
    const { result } = mutation({ mutationFn: async () => "x" });

    act(() => result.current.mutate("x"));

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
  } finally {
    onlineManager.setOnline(true);
  }
});
