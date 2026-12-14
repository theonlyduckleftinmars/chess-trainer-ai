import { waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { otherSession } from "@/test/helpers";
import { boardVisionHandlers } from "@/test/boardVisionServer";
import {
  boardVisionStore,
  savedFrom,
  type BoardVisionStore,
} from "@/test/boardVisionStore";
import { signedInClient } from "@/test/boardVisionProgress";
import { failure, fakeServer, plain, reply } from "@/test/fakeServer";
import type { QueryClient } from "@tanstack/react-query";
import { dayNumber, newProgress, SQUARES, type Progress } from "./mastery";
import { dayIso, PROGRESS_KEY } from "./saved";
import {
  BATCH_SIZE,
  currentProgress,
  flushUnsaved,
  MAX_RETRIES,
  recordAnswer,
  retryable,
  retryDelay,
  SAVE_KEY,
  UNSAVED_KEY,
} from "./saving";
import { ApiError, NETWORK_ERROR } from "@/lib/api";

const DAY = dayNumber(new Date());
const POST = "POST /board-vision/answers";

let client: QueryClient;
type Signed = Awaited<ReturnType<typeof signedInClient>>;
let switchTo: Signed["switchTo"];
let signOut: Signed["signOut"];
let store: BoardVisionStore;

function serve(extra: Parameters<typeof fakeServer>[0] = {}) {
  const server = fakeServer({ ...boardVisionHandlers(store), ...extra });
  return {
    server,
    posts: () => server.calls.filter((call) => call.key === POST),
  };
}

function answer(item: string, ok = true, ms = 800, day = DAY) {
  recordAnswer(client, { step: "fw", item, ok, ms }, day, 1);
}

function answers(count: number, from = 0) {
  SQUARES.slice(from, from + count).forEach((square) => answer(square));
}

const statuses = () =>
  client
    .getMutationCache()
    .findAll({ mutationKey: SAVE_KEY })
    .map((mutation) => mutation.state);

async function settle() {
  for (let round = 0; round < 12; round += 1) {
    await vi.advanceTimersByTimeAsync(0);
  }
}

function localDate() {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

beforeEach(async () => {
  const signed = await signedInClient();
  client = signed.client;
  switchTo = signed.switchTo;
  signOut = signed.signOut;
  store = boardVisionStore();
  client.setQueryData(PROGRESS_KEY, newProgress(DAY));
});

afterEach(() => {
  vi.useRealTimers();
});

describe("batching", () => {
  test("nothing is sent before the tenth answer, and the tenth sends all ten with the player's local day", async () => {
    const { posts } = serve();
    answers(BATCH_SIZE - 1);

    expect(posts()).toHaveLength(0);

    answers(1, BATCH_SIZE - 1);

    await waitFor(() => expect(posts()).toHaveLength(1));
    const body = posts()[0]!.body as { answers: unknown[]; played_on: string };
    expect(body.answers).toHaveLength(BATCH_SIZE);
    expect(body.played_on).toBe(localDate());
  });

  test("each answer goes out as skill, side, item, right and a whole number of milliseconds, kept within the server's bounds", async () => {
    const { posts } = serve();
    recordAnswer(
      client,
      { step: "nb", item: "h8", ok: false, ms: 4200.6 },
      DAY,
      1,
    );
    recordAnswer(
      client,
      { step: "play", item: "check", ok: true, ms: 9e9 },
      DAY,
      1,
    );
    recordAnswer(client, { step: "fb", item: "a1", ok: true, ms: -3 }, DAY, 1);

    flushUnsaved(client);

    await waitFor(() => expect(posts()).toHaveLength(1));
    expect((posts()[0]!.body as { answers: unknown[] }).answers).toEqual([
      { skill: "name", side: "black", item: "h8", right: false, ms: 4201 },
      { skill: "move", side: "white", item: "check", right: true, ms: 600_000 },
      { skill: "find", side: "black", item: "a1", right: true, ms: 0 },
    ]);
  });

  test("flushing sends what is waiting once, and sends nothing when nothing is", async () => {
    const { posts } = serve();
    answers(3);

    flushUnsaved(client);
    flushUnsaved(client);

    await waitFor(() => expect(posts()).toHaveLength(1));
    expect((posts()[0]!.body as { answers: unknown[] }).answers).toHaveLength(
      3,
    );
    await waitFor(() => expect(statuses().at(-1)?.status).toBe("success"));
    expect(posts()).toHaveLength(1);
  });

  test("a new local day starts a batch of its own, so a batch never spans midnight", async () => {
    const { posts } = serve();
    answer("a1", true, 800, DAY);
    answer("a2", true, 800, DAY);
    answer("a3", true, 800, DAY + 1);
    flushUnsaved(client);

    await waitFor(() => expect(posts()).toHaveLength(2));
    const bodies = posts().map(
      (call) => call.body as { answers: { item: string }[]; played_on: string },
    );
    expect(bodies.map((body) => body.played_on)).toEqual([
      dayIso(DAY),
      dayIso(DAY + 1),
    ]);
    expect(bodies.map((body) => body.answers.map((a) => a.item))).toEqual([
      ["a1", "a2"],
      ["a3"],
    ]);
  });

  test("answers of different sessions never share a batch", async () => {
    const { posts } = serve();
    recordAnswer(client, { step: "fw", item: "a1", ok: true, ms: 800 }, DAY, 1);
    recordAnswer(client, { step: "fw", item: "a2", ok: true, ms: 800 }, DAY, 2);
    flushUnsaved(client);

    await waitFor(() => expect(posts()).toHaveLength(2));
    expect(
      posts().map((call) => (call.body as { answers: unknown[] }).answers),
    ).toHaveLength(2);
    expect(
      posts().map(
        (call) =>
          (call.body as { answers: { item: string }[] }).answers[0]!.item,
      ),
    ).toEqual(["a1", "a2"]);
  });

  test("an item that is not in its step is refused before anything is recorded", () => {
    expect(() =>
      recordAnswer(client, { step: "fw", item: "z9", ok: true, ms: 1 }, DAY, 1),
    ).toThrow(RangeError);
    expect(client.getQueryData(UNSAVED_KEY)).toBeUndefined();
  });

  test("answers show at once, on top of the saved progress, and the saved progress itself is left alone", () => {
    const saved = client.getQueryData<Progress>(PROGRESS_KEY)!;

    answer("e4");

    expect(currentProgress(client)!.steps.fw.e4).toMatchObject({
      state: "learning",
      run: 1,
    });
    expect(client.getQueryData(PROGRESS_KEY)).toBe(saved);
    expect(saved.steps.fw.e4!.state).toBe("new");
  });
});

describe("one batch at a time, in order", () => {
  test("a second batch waits for the first, and goes out only after it is answered", async () => {
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    const { posts } = serve({
      [POST]: async (call) => {
        if (posts().length === 1) await held;
        return reply(store.answer(call.body as never));
      },
    });

    answers(BATCH_SIZE);
    answers(BATCH_SIZE, BATCH_SIZE);
    await waitFor(() => expect(posts()).toHaveLength(1));
    await new Promise((done) => setTimeout(done, 30));

    expect(posts()).toHaveLength(1);

    release();

    await waitFor(() => expect(posts()).toHaveLength(2));
    const firsts = posts().map(
      (call) => (call.body as { answers: { item: string }[] }).answers[0]!.item,
    );
    expect(firsts).toEqual([SQUARES[0], SQUARES[BATCH_SIZE]]);
  });
});

describe("the response replaces local progress", () => {
  test("what the server answers is what is shown, and an answer made meanwhile stays on top of it", async () => {
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    const theirs = newProgress(DAY);
    const serverSays = {
      ...theirs,
      steps: {
        ...theirs.steps,
        fw: {
          ...theirs.steps.fw,
          a1: {
            state: "known" as const,
            run: 3,
            runDays: 1,
            lastDay: DAY,
            due: DAY + 1,
          },
        },
      },
    };
    serve({
      [POST]: async () => {
        await held;
        return reply(savedFrom(serverSays));
      },
    });
    answers(BATCH_SIZE);
    answer("h8");
    expect(currentProgress(client)!.steps.fw.a1).toMatchObject({ run: 1 });

    release();

    await waitFor(() =>
      expect(client.getQueryData<Progress>(PROGRESS_KEY)!.steps.fw.a1).toEqual(
        serverSays.steps.fw.a1,
      ),
    );
    await waitFor(() => expect(statuses().at(-1)?.status).toBe("success"));
    expect(currentProgress(client)!.steps.fw.a1).toEqual(
      serverSays.steps.fw.a1,
    );
    expect(currentProgress(client)!.steps.fw.b2).toMatchObject({
      state: "new",
    });
    expect(currentProgress(client)!.steps.fw.h8).toMatchObject({
      state: "learning",
      run: 1,
    });
    expect(client.getQueryData<unknown[]>(UNSAVED_KEY)).toHaveLength(1);
  });

  test("the next check comes from the server's next_check_at, as the player's own local day", async () => {
    const mastered = newProgress(DAY);
    serve({
      [POST]: () =>
        reply({
          ...savedFrom(mastered),
          next_check_at: new Date(2026, 11, 28, 12).toISOString(),
        }),
    });
    answers(BATCH_SIZE);

    await waitFor(() =>
      expect(client.getQueryData<Progress>(PROGRESS_KEY)!.checkAt).toBe(
        dayNumber(new Date(2026, 11, 28)),
      ),
    );
  });
});

describe("which failures are tried again", () => {
  test.each([
    ["a network error", () => Promise.reject(new TypeError("offline"))],
    ["a 500", () => failure(500, "internal_error")],
    ["a 503", () => failure(503, "service_unavailable")],
    [
      "a 502 from a proxy with no envelope",
      () => plain(502, "<html>bad</html>"),
    ],
    ["a 429", () => failure(429, "rate_limited")],
  ])("%s is tried again with the same body, after a wait", async (_, fail) => {
    vi.useFakeTimers();
    let calls = 0;
    const { posts } = serve({
      [POST]: async (call) => {
        calls += 1;
        if (calls === 1) return fail();
        return reply(store.answer(call.body as never));
      },
    });
    answers(BATCH_SIZE);
    await settle();

    expect(posts()).toHaveLength(1);
    expect(statuses().at(-1)).toMatchObject({
      status: "pending",
      failureCount: 1,
    });
    await vi.advanceTimersByTimeAsync(retryDelay(0) - 1);
    expect(posts()).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    await settle();

    expect(posts()).toHaveLength(2);
    expect(posts()[1]!.body).toEqual(posts()[0]!.body);
    expect(statuses().at(-1)?.status).toBe("success");
    expect(client.getQueryData<unknown[]>(UNSAVED_KEY)).toEqual([]);
  });

  test.each([
    ["a 400", failure(400, "bad_request")],
    ["a 401", failure(401, "unauthorized")],
    ["a 403", failure(403, "forbidden")],
    ["a 404", failure(404, "not_found")],
    ["a 409", failure(409, "conflict")],
    ["a 413", failure(413, "payload_too_large")],
    ["a 422 for a locked step", failure(422, "stage_locked")],
    ["a 422 for a bad request", failure(422, "invalid_request")],
    ["a 4xx with no envelope", plain(418, "teapot")],
  ])("%s is not tried again: the batch is dropped", async (_, response) => {
    vi.useFakeTimers();
    const { posts } = serve({ [POST]: () => response.clone() });
    answers(BATCH_SIZE);
    await settle();

    await vi.advanceTimersByTimeAsync(120_000);
    await settle();

    expect(posts()).toHaveLength(1);
    expect(statuses().at(-1)).toMatchObject({
      status: "error",
      failureCount: 1,
    });
    expect(client.getQueryData<unknown[]>(UNSAVED_KEY)).toEqual([]);
    expect(currentProgress(client)!.steps.fw.a1!.state).toBe("new");
  });

  test("a 200 that the schema cannot read is not sent again either, because the server took it", async () => {
    vi.useFakeTimers();
    const { posts } = serve({ [POST]: () => reply({ items: "nope" }) });
    answers(BATCH_SIZE);
    await settle();

    await vi.advanceTimersByTimeAsync(120_000);
    await settle();

    expect(posts()).toHaveLength(1);
    expect(statuses().at(-1)?.error).toMatchObject({ code: "bad_response" });
  });

  test("it gives up after its retries, each wait longer than the last, and drops the batch", async () => {
    vi.useFakeTimers();
    const { posts } = serve({
      [POST]: () => failure(503, "service_unavailable"),
    });
    answers(BATCH_SIZE);
    await settle();

    const waits: number[] = [];
    for (let retry = 0; retry < MAX_RETRIES; retry += 1) {
      const wait = retryDelay(retry);
      waits.push(wait);
      await vi.advanceTimersByTimeAsync(wait - 1);
      expect(posts()).toHaveLength(retry + 1);
      await vi.advanceTimersByTimeAsync(1);
      await settle();
    }

    expect(posts()).toHaveLength(MAX_RETRIES + 1);
    expect(waits).toEqual([...waits].sort((a, b) => a - b));
    expect(new Set(waits).size).toBeGreaterThan(1);
    await vi.advanceTimersByTimeAsync(120_000);
    expect(posts()).toHaveLength(MAX_RETRIES + 1);
    expect(statuses().at(-1)).toMatchObject({
      status: "error",
      failureCount: MAX_RETRIES + 1,
    });
    expect(client.getQueryData<unknown[]>(UNSAVED_KEY)).toEqual([]);
  });

  test("a batch that is dropped does not stop the one behind it", async () => {
    vi.useFakeTimers();
    let calls = 0;
    const { posts } = serve({
      [POST]: async (call) => {
        calls += 1;
        if (calls === 1) return failure(422, "stage_locked");
        return reply(store.answer(call.body as never));
      },
    });
    answers(BATCH_SIZE);
    answers(BATCH_SIZE, BATCH_SIZE);
    await settle();

    expect(posts()).toHaveLength(2);
    expect(statuses().map((state) => state.status)).toEqual([
      "error",
      "success",
    ]);
    expect(currentProgress(client)!.steps.fw[SQUARES[BATCH_SIZE]!]!.state).toBe(
      "learning",
    );
    expect(currentProgress(client)!.steps.fw.a1!.state).toBe("new");
  });

  test.each([
    [undefined, NETWORK_ERROR, true],
    [undefined, "bad_response", false],
    [499, "x", false],
    [500, "x", true],
    [599, "x", true],
    [429, "rate_limited", true],
    [422, "stage_locked", false],
  ])("status %s with code %s is retryable: %s", (status, code, expected) => {
    expect(retryable(new ApiError(code, undefined, status))).toBe(expected);
  });
});

describe("another account", () => {
  test("signing out clears the saved progress and the answers waiting, so the next sign-in starts from the server", () => {
    answers(3);
    expect(currentProgress(client)).toBeDefined();

    signOut();

    expect(client.getQueryData(PROGRESS_KEY)).toBeUndefined();
    expect(client.getQueryData(UNSAVED_KEY)).toBeUndefined();
    expect(currentProgress(client)).toBeUndefined();
  });

  test("answers made with nobody signed in are never sent, and are dropped with a sign-in message", async () => {
    vi.useFakeTimers();
    const { posts } = serve();
    signOut();
    answers(3);

    flushUnsaved(client);
    await settle();
    await vi.advanceTimersByTimeAsync(120_000);

    expect(posts()).toHaveLength(0);
    expect(statuses().at(-1)).toMatchObject({
      status: "error",
      error: { code: "unauthorized" },
    });
    expect(client.getQueryData<unknown[]>(UNSAVED_KEY)).toEqual([]);
  });

  test("answers waiting to be sent are gone when another account is shown, and never go out as theirs", async () => {
    const { posts } = serve();
    answers(3);

    switchTo(otherSession);
    flushUnsaved(client);
    await new Promise((done) => setTimeout(done, 30));

    expect(posts()).toHaveLength(0);
    expect(currentProgress(client)).toBeUndefined();
  });

  test("a reply that comes back after the switch is not shown to the new account", async () => {
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    const { posts } = serve({
      [POST]: async (call) => {
        await held;
        return reply(store.answer(call.body as never));
      },
    });
    answers(BATCH_SIZE);
    await waitFor(() => expect(posts()).toHaveLength(1));

    switchTo(otherSession);
    release();
    await new Promise((done) => setTimeout(done, 30));

    expect(client.getQueryData(PROGRESS_KEY)).toBeUndefined();
    expect(client.getQueryData(UNSAVED_KEY)).toBeUndefined();
  });

  test("a retry after the switch is not sent with the new account's token", async () => {
    vi.useFakeTimers();
    const { posts } = serve({
      [POST]: () => failure(503, "service_unavailable"),
    });
    answers(BATCH_SIZE);
    await settle();
    expect(posts()).toHaveLength(1);

    switchTo(otherSession);
    await vi.advanceTimersByTimeAsync(120_000);
    await settle();

    expect(posts()).toHaveLength(1);
    expect(
      posts().every(
        (call) => call.headers.get("authorization") === "Bearer access",
      ),
    ).toBe(true);
  });
});
