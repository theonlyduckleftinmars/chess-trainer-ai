import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { MOVE_LIST_KEY, setMoveList, useMoveList } from "./useMoveList";

const shown = () => renderHook(() => useMoveList()[0]);

afterEach(() => {
  vi.restoreAllMocks();
  setMoveList(false);
});

test("is off until it is turned on, and keeps the choice under one fixed key", () => {
  const view = shown();
  expect(view.result.current).toBe(false);

  act(() => setMoveList(true));

  expect(view.result.current).toBe(true);
  expect(localStorage.getItem(MOVE_LIST_KEY)).toBe("on");
  expect(localStorage.length).toBe(1);

  act(() => setMoveList(false));

  expect(view.result.current).toBe(false);
  expect(localStorage.getItem(MOVE_LIST_KEY)).toBe("off");
});

test("is still on after a reload, and nothing but the exact stored value turns it on", async () => {
  setMoveList(true);
  vi.resetModules();
  const reloaded = await import("./useMoveList");
  expect(renderHook(() => reloaded.useMoveList()[0]).result.current).toBe(true);

  for (const value of ["", "ON", "true", "1", "yes", "on "]) {
    localStorage.setItem(MOVE_LIST_KEY, value);
    expect(renderHook(() => reloaded.useMoveList()[0]).result.current).toBe(
      false,
    );
  }
});

test("is off when storage cannot be read", () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new DOMException("blocked", "SecurityError");
  });

  expect(shown().result.current).toBe(false);
});

test("stays on for this page load when the write fails, and goes back to the stored value after a later write", () => {
  const view = shown();
  const write = vi
    .spyOn(Storage.prototype, "setItem")
    .mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });

  act(() => setMoveList(true));

  expect(view.result.current).toBe(true);
  expect(localStorage.getItem(MOVE_LIST_KEY)).toBeNull();

  write.mockRestore();
  act(() => setMoveList(false));

  expect(view.result.current).toBe(false);
});

test("follows a change made in another tab, and ignores a storage event for any other key", () => {
  const view = shown();

  act(() => {
    localStorage.setItem(MOVE_LIST_KEY, "on");
    window.dispatchEvent(new StorageEvent("storage", { key: MOVE_LIST_KEY }));
  });
  expect(view.result.current).toBe(true);

  act(() => {
    localStorage.setItem(MOVE_LIST_KEY, "off");
    window.dispatchEvent(new StorageEvent("storage", { key: "other" }));
  });
  expect(view.result.current).toBe(true);

  act(() => {
    window.dispatchEvent(new StorageEvent("storage", { key: MOVE_LIST_KEY }));
  });
  expect(view.result.current).toBe(false);
});

test("a change in another tab replaces a value that could not be saved", () => {
  const view = shown();
  const write = vi
    .spyOn(Storage.prototype, "setItem")
    .mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
  act(() => setMoveList(true));
  write.mockRestore();

  act(() => {
    localStorage.setItem(MOVE_LIST_KEY, "off");
    window.dispatchEvent(new StorageEvent("storage", { key: MOVE_LIST_KEY }));
  });

  expect(view.result.current).toBe(false);
});

test("every reader hears a change", () => {
  const first = shown();
  const second = shown();

  act(() => setMoveList(true));

  expect([first.result.current, second.result.current]).toEqual([true, true]);
});
