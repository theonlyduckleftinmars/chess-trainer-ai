import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import { auth } from "@/auth/client";
import { watchSession } from "@/auth/session";
import { ApiError } from "@/lib/api";
import { attemptPuzzle, puzzleSchema } from "@/lib/puzzles";
import { otherSession, session, storeSession } from "@/test/helpers";
import { aPuzzle, BEST } from "@/test/puzzlesServer";
import { useAttempt } from "./useAttempt";

vi.mock("@/lib/puzzles", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/puzzles")>()),
  attemptPuzzle: vi.fn(),
}));

const puzzle = puzzleSchema.parse(aPuzzle());
const attempt = { move: BEST, wrongTries: 0, hints: 0 };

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

async function goneAfter(answer: Promise<void>) {
  vi.mocked(attemptPuzzle).mockImplementation(async () => {
    await answer;
    throw new ApiError("not_found");
  });
  const onStale = vi.fn();
  const { result } = renderHook(() => useAttempt(puzzle, vi.fn(), onStale), {
    wrapper,
  });
  await act(async () => result.current.mutate(attempt));
  return { onStale, result };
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

test("an answer that the puzzle is gone tells the page, while the account that asked is still shown", async () => {
  const { onStale, result } = await goneAfter(Promise.resolve());

  await waitFor(() => expect(result.current.isError).toBe(true));

  expect(result.current.error).toMatchObject({ code: "not_found" });
  expect(onStale).toHaveBeenCalledTimes(1);
});

test("an answer that the puzzle is gone does not reach the page of another account that took over before it came", async () => {
  let release = () => {};
  const { onStale, result } = await goneAfter(
    new Promise<void>((resolve) => (release = resolve)),
  );

  change("SIGNED_IN", otherSession);
  release();

  await waitFor(() => expect(result.current.isError).toBe(true));
  expect(result.current.error).toMatchObject({ code: "unauthorized" });
  expect(onStale).not.toHaveBeenCalled();
});

test("nor when storage already holds another account that this tab has not heard of", async () => {
  let release = () => {};
  const { onStale, result } = await goneAfter(
    new Promise<void>((resolve) => (release = resolve)),
  );

  storeSession(otherSession);
  release();

  await waitFor(() => expect(result.current.isError).toBe(true));
  expect(result.current.error).toMatchObject({ code: "unauthorized" });
  expect(onStale).not.toHaveBeenCalled();
});
