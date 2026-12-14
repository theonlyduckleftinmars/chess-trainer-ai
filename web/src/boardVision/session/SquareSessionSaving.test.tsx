import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { unlocking } from "@/test/boardVisionProgress";
import { boardVisionHandlers } from "@/test/boardVisionServer";
import { boardVisionStore } from "@/test/boardVisionStore";
import { asked, clock, find } from "@/test/boardVisionSession";
import { failure, fakeServer, reply } from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";
import type { SessionId } from "../mastery";

const POST = "POST /board-vision/answers";

function serve(step: SessionId, extra: Parameters<typeof fakeServer>[0] = {}) {
  const store = boardVisionStore(unlocking(step));
  const server = fakeServer({ ...boardVisionHandlers(store), ...extra });
  return {
    store,
    posts: () => server.calls.filter((call) => call.key === POST),
  };
}

const open = (step: SessionId) =>
  renderAt(`/board-vision/session/${step}`, session, unlocking(step));

const endNow = () =>
  fireEvent.click(screen.getByRole("button", { name: "End session" }));

function answerRight(times: number) {
  for (let at = 0; at < times; at += 1) find(asked());
}

test("a session is saved when it ends, in one batch with the player's local day, and the end page says so", async () => {
  clock();
  const { posts } = serve("fw");
  await open("fw");
  answerRight(3);

  endNow();

  await screen.findByRole("heading", { level: 1, name: "Session ended." });
  await screen.findByText("Progress saved.");
  expect(posts()).toHaveLength(1);
  const body = posts()[0]!.body as { answers: unknown[]; played_on: string };
  expect(body.answers).toHaveLength(3);
  expect(body.played_on).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  expect(posts()[0]!.headers.get("authorization")).toBe("Bearer access");
});

test("a whole session goes out every ten answers, so the end has nothing left to send", async () => {
  clock();
  const { posts } = serve("fw");
  await open("fw");

  answerRight(20);

  await screen.findByRole("heading", { level: 1, name: "Session done." });
  await screen.findByText("Progress saved.");
  expect(
    posts().map((call) => (call.body as { answers: unknown[] }).answers.length),
  ).toEqual([10, 10]);
});

test("leaving a session by the link back sends the answers made so far", async () => {
  clock();
  const { posts } = serve("fw");
  await open("fw");
  answerRight(2);

  fireEvent.click(screen.getByRole("link", { name: "Board vision" }));

  await waitFor(() => expect(posts()).toHaveLength(1));
  expect((posts()[0]!.body as { answers: unknown[] }).answers).toHaveLength(2);
});

test("a session with no answer sends nothing", async () => {
  clock();
  const { posts } = serve("fw");
  await open("fw");

  endNow();

  await screen.findByRole("heading", { level: 1, name: "Session ended." });
  expect(posts()).toHaveLength(0);
  expect(screen.queryByRole("status")).toBeNull();
});

test("a refused save leaves the whole end page, and says in words that the session was not saved", async () => {
  clock();
  const { posts } = serve("fw", {
    [POST]: () => failure(422, "stage_locked", "req-3"),
  });
  await open("fw");
  answerRight(2);

  endNow();

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "Couldn't save this session. That step isn't open yet, so those answers were not counted.",
  );
  expect(alert.textContent).toContain("Request ID: req-3");
  expect(posts()).toHaveLength(1);
  expect(
    screen.getByRole("heading", { level: 1, name: "Session ended." }),
  ).toBeDefined();
  expect(
    within(screen.getByRole("region", { name: "What moved up" })).getByText(
      "Now learning",
    ),
  ).toBeDefined();
  expect(screen.getByRole("region", { name: "Next session" })).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Back to Board vision" }),
  ).toBeDefined();
});

test("a session whose first batch is refused and second is saved says on its end page and on the hub that it was not saved, and never that it was", async () => {
  clock();
  let calls = 0;
  const store = boardVisionStore(unlocking("fw"));
  const { posts } = serve("fw", {
    [POST]: (call) => {
      calls += 1;
      return calls === 1
        ? failure(422, "stage_locked", "req-6")
        : reply(store.answer(call.body as never));
    },
  });
  await open("fw");

  answerRight(20);

  await screen.findByRole("heading", { level: 1, name: "Session done." });
  await waitFor(() => expect(posts()).toHaveLength(2));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "Couldn't save this session. That step isn't open yet, so those answers were not counted.",
  );
  expect(alert.textContent).toContain("Request ID: req-6");
  await waitFor(() => expect(store.bodies).toHaveLength(1));
  expect(screen.queryByText("Progress saved.")).toBeNull();

  fireEvent.click(screen.getByRole("link", { name: "Back to Board vision" }));

  expect((await screen.findByRole("alert")).textContent).toContain(
    "Couldn't save this session.",
  );
  expect(screen.queryByText("Progress saved.")).toBeNull();
});

test("a save that cannot be reached yet says it will try again, and the end page stays", async () => {
  clock();
  serve("fw", { [POST]: () => failure(503, "service_unavailable") });
  await open("fw");
  answerRight(2);

  endNow();

  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe(
      "Not saved yet, retrying.",
    ),
  );
  expect(
    screen.getByRole("heading", { level: 1, name: "Session ended." }),
  ).toBeDefined();
  expect(screen.getByRole("region", { name: "What moved up" })).toBeDefined();
});
