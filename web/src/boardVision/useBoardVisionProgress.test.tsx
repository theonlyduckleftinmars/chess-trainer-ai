import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { expect, test } from "vitest";
import { createQueryClient } from "@/lib/queryClient";
import { CHECK_EVERY_DAYS } from "./mastery";
import { useBoardVisionProgress } from "./useBoardVisionProgress";

const QUICK = 800;

function wrapperFor(client = createQueryClient()) {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
}

test("starts with every item new", () => {
  const { result } = renderHook(() => useBoardVisionProgress(), {
    wrapper: wrapperFor(),
  });

  expect(Object.values(result.current.progress.steps.fw)).toHaveLength(64);
  expect(
    Object.values(result.current.progress.steps.fw).every(
      (item) => item.state === "new",
    ),
  ).toBe(true);
});

test("an answer updates the progress for everything that reads it", async () => {
  const wrapper = wrapperFor();
  const first = renderHook(() => useBoardVisionProgress(), { wrapper });
  const second = renderHook(() => useBoardVisionProgress(), { wrapper });

  act(() => {
    first.result.current.answer("fw", "e4", true, QUICK);
  });

  await waitFor(() => {
    expect(first.result.current.progress.steps.fw.e4?.state).toBe("learning");
    expect(second.result.current.progress.steps.fw.e4?.run).toBe(1);
  });
});

test("progress lasts while the page stays open, across a remount, and is not stored", () => {
  const wrapper = wrapperFor();
  const before = renderHook(() => useBoardVisionProgress(), { wrapper });
  act(() => {
    before.result.current.answer("fw", "e4", true, QUICK);
  });
  before.unmount();

  const after = renderHook(() => useBoardVisionProgress(), { wrapper });

  expect(after.result.current.progress.steps.fw.e4?.run).toBe(1);
  expect(localStorage.length).toBe(0);
  expect(sessionStorage.length).toBe(0);
});

test("a cleared cache, as on a change of user, starts again from new", () => {
  const client = createQueryClient();
  const wrapper = wrapperFor(client);
  const before = renderHook(() => useBoardVisionProgress(), { wrapper });
  act(() => {
    before.result.current.answer("fw", "e4", true, QUICK);
  });
  before.unmount();
  client.clear();

  const after = renderHook(() => useBoardVisionProgress(), { wrapper });

  expect(after.result.current.progress.steps.fw.e4?.state).toBe("new");
});

test("scheduling the check moves it a full interval from today and keeps the answers", async () => {
  const { result } = renderHook(() => useBoardVisionProgress(), {
    wrapper: wrapperFor(),
  });
  act(() => {
    result.current.answer("fw", "e4", true, QUICK);
  });
  act(() => {
    result.current.scheduleCheck();
  });

  await waitFor(() => {
    expect(result.current.progress.checkAt).toBe(
      result.current.today + CHECK_EVERY_DAYS,
    );
  });
  expect(result.current.progress.steps.fw.e4?.run).toBe(1);
});

test("an answer hands back the progress it produced", () => {
  const { result } = renderHook(() => useBoardVisionProgress(), {
    wrapper: wrapperFor(),
  });
  let after;
  act(() => {
    after = result.current.answer("fw", "e4", true, QUICK);
  });

  expect(after).toMatchObject({ steps: { fw: { e4: { state: "learning" } } } });
});
