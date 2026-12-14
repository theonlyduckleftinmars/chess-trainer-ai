import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import { signedInClient } from "@/test/boardVisionProgress";
import { boardVisionHandlers } from "@/test/boardVisionServer";
import { boardVisionStore } from "@/test/boardVisionStore";
import { fakeServer, reply } from "@/test/fakeServer";
import { dayNumber, dueItems } from "./mastery";
import { isoDay } from "./saved";
import { ProgressGate } from "./ProgressGate";
import { useBoardVisionProgress } from "./useBoardVisionProgress";

const QUICK = 800;

let client: QueryClient;

function wrapper({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={client}>
      <ProgressGate>{children}</ProgressGate>
    </QueryClientProvider>
  );
}

async function loaded() {
  const view = renderHook(() => useBoardVisionProgress(), { wrapper });
  await waitFor(() => expect(view.result.current).not.toBeNull());
  return view;
}

const row = (item: string, overrides: Record<string, unknown> = {}) => ({
  skill: "find",
  side: "white",
  item,
  state: "known",
  run: 3,
  run_days: 1,
  last_day: "2026-12-10",
  due_on: "2026-12-11",
  ...overrides,
});

beforeEach(async () => {
  client = (await signedInClient()).client;
});

test("it loads the saved progress with the account's token and turns the rows into items", async () => {
  const server = fakeServer({
    "GET /board-vision/progress": () =>
      reply({
        items: [
          row("e4"),
          row("a1", {
            side: "black",
            skill: "name",
            state: "learning",
            run: 1,
            last_day: "2026-12-10",
            due_on: "2026-12-10",
          }),
          row("pawn", { skill: "move", state: "mastered", run_days: 2 }),
          row("z9"),
          row("e4", { skill: "move", side: "black" }),
        ],
        next_check_at: null,
      }),
  });

  const { result } = await loaded();

  expect(server.keys()).toEqual(["GET /board-vision/progress"]);
  expect(server.calls[0]!.headers.get("authorization")).toBe("Bearer access");
  const { steps } = result.current.progress;
  expect(steps.fw.e4).toEqual({
    state: "known",
    run: 3,
    runDays: 1,
    lastDay: isoDay("2026-12-10"),
    due: isoDay("2026-12-11"),
  });
  expect(steps.nb.a1).toMatchObject({ state: "learning", run: 1 });
  expect(steps.play.pawn).toMatchObject({ state: "mastered", runDays: 2 });
  expect(steps.fw.a1!.state).toBe("new");
  expect(Object.keys(steps.fw)).toHaveLength(64);
  expect(steps.fw).not.toHaveProperty("z9");
  expect(Object.keys(steps.play)).toHaveLength(5);
});

test("what is due comes from the player's own local day, not from the server's", async () => {
  fakeServer({
    "GET /board-vision/progress": () =>
      reply({
        items: [
          row("a1", { due_on: "2026-12-11" }),
          row("a2", { due_on: "2026-12-12" }),
        ],
        next_check_at: null,
      }),
  });

  const { result } = await loaded();
  const { progress } = result.current;

  expect(dueItems(progress, "fw", isoDay("2026-12-10"))).toEqual([]);
  expect(dueItems(progress, "fw", isoDay("2026-12-11"))).toEqual(["a1"]);
  expect(dueItems(progress, "fw", isoDay("2026-12-12"))).toEqual(["a1", "a2"]);
});

test("the next check is the local day of next_check_at, or a full interval away when there is none", async () => {
  fakeServer({
    "GET /board-vision/progress": () =>
      reply({
        items: [],
        next_check_at: new Date(2026, 11, 30, 23, 30).toISOString(),
      }),
  });

  const { result } = await loaded();

  expect(result.current.progress.checkAt).toBe(
    dayNumber(new Date(2026, 11, 30)),
  );
});

test("a new learner, with nothing saved, has every item new", async () => {
  fakeServer({
    "GET /board-vision/progress": () =>
      reply({ items: [], next_check_at: null }),
  });

  const { result } = await loaded();

  for (const table of Object.values(result.current.progress.steps)) {
    expect(Object.values(table).every((item) => item.state === "new")).toBe(
      true,
    );
  }
});

test("an answer updates everything that reads the progress, and is handed back", async () => {
  fakeServer(boardVisionHandlers(boardVisionStore()));
  const first = await loaded();
  const second = renderHook(() => useBoardVisionProgress(), { wrapper });
  let after;

  act(() => {
    after = first.result.current.answer("fw", "e4", true, QUICK);
  });

  await waitFor(() => {
    expect(first.result.current.progress.steps.fw.e4?.state).toBe("learning");
    expect(second.result.current.progress.steps.fw.e4?.run).toBe(1);
  });
  expect(after).toMatchObject({ steps: { fw: { e4: { state: "learning" } } } });
});

test("progress stays across a remount without a second fetch, and nothing is written to storage", async () => {
  const server = fakeServer(boardVisionHandlers(boardVisionStore()));
  const before = await loaded();
  act(() => {
    before.result.current.answer("fw", "e4", true, QUICK);
  });
  before.unmount();

  const after = await loaded();

  expect(after.result.current.progress.steps.fw.e4?.run).toBe(1);
  expect(server.count("GET /board-vision/progress")).toBe(1);
  expect(sessionStorage.length).toBe(0);
  expect(
    Object.keys(localStorage).every((key) => key.startsWith("supabase")),
  ).toBe(true);
});

test("asking for the progress before it has loaded is a mistake, not an empty page", () => {
  const quiet = vi.spyOn(console, "error").mockImplementation(() => undefined);

  expect(() =>
    renderHook(() => useBoardVisionProgress(), {
      wrapper: ({ children }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      ),
    }),
  ).toThrow("not loaded");
  quiet.mockRestore();
});
