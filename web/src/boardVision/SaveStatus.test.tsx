import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { signedInClient } from "@/test/boardVisionProgress";
import { boardVisionHandlers } from "@/test/boardVisionServer";
import { boardVisionStore } from "@/test/boardVisionStore";
import { failure, fakeServer, reply } from "@/test/fakeServer";
import { dayNumber, newProgress, SQUARES } from "./mastery";
import { MAX_RETRIES, flushUnsaved, recordAnswer, retryDelay } from "./saving";
import { PROGRESS_KEY } from "./saved";
import { SaveStatus } from "./SaveStatus";

const POST = "POST /board-vision/answers";
const DAY = dayNumber(new Date());

let client: QueryClient;

function show(showSaved = false) {
  render(
    <QueryClientProvider client={client}>
      <SaveStatus showSaved={showSaved} />
    </QueryClientProvider>,
  );
}

function saveSession(session = 1, answers = 3) {
  act(() => {
    SQUARES.slice(0, answers).forEach((item) =>
      recordAnswer(
        client,
        { step: "fw", item, ok: true, ms: 800 },
        DAY,
        session,
      ),
    );
    flushUnsaved(client);
  });
}

const outcomes = () =>
  client
    .getMutationCache()
    .getAll()
    .map((mutation) => mutation.state.status);

async function runOut() {
  for (let round = 0; round < 12; round += 1) {
    await act(() => vi.advanceTimersByTimeAsync(1));
  }
}

async function giveUp() {
  await runOut();
  for (let retry = 0; retry < MAX_RETRIES; retry += 1) {
    await act(() => vi.advanceTimersByTimeAsync(retryDelay(retry)));
    await runOut();
  }
}

beforeEach(async () => {
  client = (await signedInClient()).client;
  client.setQueryData(PROGRESS_KEY, newProgress(DAY));
});

afterEach(() => {
  vi.useRealTimers();
});

test("it shows nothing before a save", () => {
  show(true);

  expect(document.body.textContent).toBe("");
});

test("while a save is out it says so quietly", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const store = boardVisionStore();
  fakeServer({
    [POST]: async (call) => {
      await held;
      return reply(store.answer(call.body as never));
    },
  });
  show(true);

  saveSession();

  expect((await screen.findByRole("status")).textContent).toBe(
    "Saving your progress...",
  );
  release();
  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe("Progress saved."),
  );
});

test("once saved it says so only where asked to", async () => {
  fakeServer(boardVisionHandlers(boardVisionStore()));
  show(false);

  saveSession();

  await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
  expect(document.body.textContent).toBe("");
});

test("a save that fails and will be tried again says so calmly, then says saved", async () => {
  vi.useFakeTimers();
  const store = boardVisionStore();
  let calls = 0;
  fakeServer({
    [POST]: async (call) => {
      calls += 1;
      return calls === 1
        ? failure(503, "service_unavailable")
        : reply(store.answer(call.body as never));
    },
  });
  show(true);

  saveSession();
  await runOut();

  const notice = screen.getByRole("status");
  expect(notice.textContent).toBe("Not saved yet, retrying.");
  expect(screen.queryByRole("alert")).toBeNull();

  await act(() => vi.advanceTimersByTimeAsync(retryDelay(0)));
  await runOut();

  expect(screen.getByRole("status").textContent).toBe("Progress saved.");
});

test.each([
  [
    "retries run out on a 503",
    () => failure(503, "service_unavailable", "req-9"),
    "The service is unavailable. Try again in a minute.",
    "service_unavailable",
  ],
  [
    "retries run out on a dropped connection",
    () => Promise.reject(new TypeError("offline")),
    "We couldn't reach the server. Check your connection and try again.",
    "network_error",
  ],
  [
    "retries run out on a 429",
    () => failure(429, "rate_limited"),
    "Too many requests. Wait a moment and try again.",
    "rate_limited",
  ],
])(
  "when %s it says the session could not be saved, in words",
  async (_, respond, words, code) => {
    vi.useFakeTimers();
    fakeServer({ [POST]: respond });
    show(true);

    saveSession();
    await giveUp();

    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain(`Couldn't save this session. ${words}`);
    expect(alert.textContent).not.toContain(code);
    expect(screen.queryByText("Not saved yet, retrying.")).toBeNull();
  },
);

test.each([
  [
    "a locked step",
    () => failure(422, "stage_locked", "req-5"),
    "That step isn't open yet, so those answers were not counted.",
  ],
  [
    "a request the server refuses",
    () => failure(422, "invalid_request", "req-5"),
    "Check what you entered and try again.",
  ],
  [
    "a code we have no words for",
    () => failure(400, "brand_new_code", "req-5"),
    "Something went wrong. Check your connection and try again.",
  ],
  [
    "a session that ended",
    () => failure(401, "unauthorized", "req-5"),
    "Sign in again to continue.",
  ],
])(
  "a refusal for %s is dropped at once, and told plainly with the request id",
  async (_, respond, words) => {
    fakeServer({ [POST]: respond });
    show(true);

    saveSession();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(`Couldn't save this session. ${words}`);
    expect(alert.textContent).toContain("Request ID: req-5");
    expect(alert.textContent).not.toMatch(
      /stage_locked|invalid_request|brand_new/,
    );
  },
);

test.each([true, false])(
  "a batch refused in the middle of a session is still told when the next batch saves, with showSaved %s",
  async (showSaved) => {
    const store = boardVisionStore();
    let calls = 0;
    fakeServer({
      [POST]: async (call) => {
        calls += 1;
        return calls === 1
          ? failure(422, "stage_locked", "req-6")
          : reply(store.answer(call.body as never));
      },
    });
    show(showSaved);

    saveSession(1, 20);

    await waitFor(() => expect(outcomes()).toEqual(["error", "success"]));
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain(
      "Couldn't save this session. That step isn't open yet, so those answers were not counted.",
    );
    expect(alert.textContent).toContain("Request ID: req-6");
    expect(screen.queryByText("Progress saved.")).toBeNull();
  },
);

test("a batch that ran out of retries is still told when the next batch saves once the server is back", async () => {
  vi.useFakeTimers();
  const store = boardVisionStore();
  let calls = 0;
  fakeServer({
    [POST]: async (call) => {
      calls += 1;
      return calls <= MAX_RETRIES + 1
        ? failure(503, "service_unavailable", "req-7")
        : reply(store.answer(call.body as never));
    },
  });
  show(true);

  saveSession(1, 20);
  await giveUp();
  await runOut();

  expect(outcomes()).toEqual(["error", "success"]);
  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain(
    "Couldn't save this session. The service is unavailable. Try again in a minute.",
  );
  expect(alert.textContent).toContain("Request ID: req-7");
  expect(screen.queryByText("Progress saved.")).toBeNull();
  expect(screen.queryByText("Not saved yet, retrying.")).toBeNull();
});

test("a later session that saves in full clears the notice of an earlier session that lost a batch", async () => {
  const store = boardVisionStore();
  let calls = 0;
  fakeServer({
    [POST]: async (call) => {
      calls += 1;
      return calls === 1
        ? failure(422, "stage_locked")
        : reply(store.answer(call.body as never));
    },
  });
  show(true);
  saveSession(1);
  await screen.findByRole("alert");

  saveSession(2);

  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(screen.getByRole("status").textContent).toBe("Progress saved.");
});

test("a later session that loses a batch of its own shows its notice, not the saved line of a session before it", async () => {
  const store = boardVisionStore();
  let calls = 0;
  fakeServer({
    [POST]: async (call) => {
      calls += 1;
      return calls === 2
        ? failure(422, "stage_locked")
        : reply(store.answer(call.body as never));
    },
  });
  show(true);
  saveSession(1);
  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe("Progress saved."),
  );

  saveSession(2);

  expect((await screen.findByRole("alert")).textContent).toContain(
    "Couldn't save this session.",
  );
  expect(screen.queryByText("Progress saved.")).toBeNull();
});
