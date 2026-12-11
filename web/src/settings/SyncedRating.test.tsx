import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { aGoal, fakeServer, reply } from "@/test/fakeServer";
import { click, renderAt, session, type } from "@/test/helpers";

const NOW = new Date("2026-12-11T20:00:00Z");
const fiveMinutesAgo = "2026-12-11T19:55:00Z";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: NOW });
});

afterEach(() => {
  vi.useRealTimers();
});

const synced = (overrides: Record<string, unknown> = {}) =>
  aGoal({
    site: "lichess",
    time_class: "rapid",
    current_rating: 1512,
    goal_rating: 1700,
    rating_synced_at: fiveMinutesAgo,
    ...overrides,
  });

type Handlers = Parameters<typeof fakeServer>[0];

async function openSettings(handlers: Handlers) {
  const server = fakeServer({
    "GET /chess-accounts": () => reply([]),
    ...handlers,
  });
  await renderAt("/settings", session);
  await waitFor(() => expect(screen.queryByText("Loading...")).toBeNull());
  return server;
}

const ratingInput = () => screen.queryByLabelText("Rating now");

test("changing a goal with a synced rating shows it as text, with no field to edit", async () => {
  await openSettings({ "GET /goals": () => reply([synced()]) });

  click("Change Lichess Rapid goal");

  expect(screen.getByText("1512 on Lichess, updated 5 min ago")).toBeDefined();
  expect(screen.getByText("Rating now")).toBeDefined();
  expect(ratingInput()).toBeNull();
});

test("saving a goal with a synced rating still sends that rating", async () => {
  let goal = synced();
  const server = await openSettings({
    "GET /goals": () => reply([goal]),
    "PUT /goals/lichess/rapid": (call) => {
      goal = synced(call.body as Record<string, unknown>);
      return reply(goal);
    },
  });
  click("Change Lichess Rapid goal");
  expect(ratingInput()).toBeNull();

  type("Goal rating", "1800");
  click("Save goal");

  const status = await screen.findByText(/^Saved the Lichess Rapid goal/);
  expect(status.textContent).toBe(
    "Saved the Lichess Rapid goal: 1512 to 1800.",
  );
  expect(
    server.calls.find((call) => call.key === "PUT /goals/lichess/rapid")?.body,
  ).toEqual({ current_rating: 1512, goal_rating: 1800 });
});

test("a goal whose rating was never synced keeps its field, unlike its synced neighbour", async () => {
  await openSettings({
    "GET /goals": () => reply([synced(), aGoal({ rating_synced_at: null })]),
  });

  click("Change chess.com Rapid goal");

  expect((screen.getByLabelText("Rating now") as HTMLInputElement).value).toBe(
    "850",
  );
  expect(screen.queryByText(/updated/)).toBeNull();

  click("Change Lichess Rapid goal");

  expect(screen.getByText("1512 on Lichess, updated 5 min ago")).toBeDefined();
  expect(ratingInput()).toBeNull();
});

test("a goal from an older API, with no synced-at at all, keeps its field, unlike a synced one", async () => {
  await openSettings({ "GET /goals": () => reply([synced(), aGoal()]) });

  click("Change chess.com Rapid goal");

  expect(ratingInput()).not.toBeNull();

  click("Change Lichess Rapid goal");

  expect(ratingInput()).toBeNull();
});

test("choosing a time control that has a synced rating swaps the field for text, and back", async () => {
  await openSettings({ "GET /goals": () => reply([synced()]) });
  fireEvent.change(screen.getByLabelText("Site"), {
    target: { value: "lichess" },
  });
  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "blitz" },
  });
  type("Rating now", "1400");
  expect(ratingInput()).not.toBeNull();

  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "rapid" },
  });

  expect(screen.getByText("1512 on Lichess, updated 5 min ago")).toBeDefined();
  expect(ratingInput()).toBeNull();

  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "blitz" },
  });

  expect(screen.queryByText(/on Lichess, updated/)).toBeNull();
  expect((screen.getByLabelText("Rating now") as HTMLInputElement).value).toBe(
    "",
  );
});

test("a synced rating that replaces a typed one is said in one plain line", async () => {
  await openSettings({
    "GET /goals": () => reply([]),
    "PUT /goals/lichess/bullet": () =>
      reply(
        synced({
          time_class: "bullet",
          current_rating: 1512,
          goal_rating: 1700,
        }),
      ),
  });
  fireEvent.change(screen.getByLabelText("Site"), {
    target: { value: "lichess" },
  });
  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "bullet" },
  });
  type("Rating now", "1200");
  type("Goal rating", "1700");

  click("Save goal");

  const status = await screen.findByText(/^Saved the Lichess Bullet goal/);
  expect(status.getAttribute("role")).toBe("status");
  expect(status.textContent).toBe(
    "Saved the Lichess Bullet goal: 1512 to 1700. Your Lichess rating is synced, so we used 1512 instead of 1200.",
  );
});

test("the override line comes only with a synced rating that differs, and goes with the next save", async () => {
  let answer = reply(aGoal({ current_rating: 900, goal_rating: 1000 }));
  await openSettings({
    "GET /goals": () => reply([]),
    "PUT /goals/chesscom/rapid": () => answer,
  });
  type("Rating now", "900");
  type("Goal rating", "1000");
  click("Save goal");
  const kept = await screen.findByText(/^Saved the chess.com Rapid goal/);
  expect(kept.textContent).toBe("Saved the chess.com Rapid goal: 900 to 1000.");

  answer = reply(
    aGoal({
      current_rating: 1512,
      goal_rating: 1700,
      rating_synced_at: fiveMinutesAgo,
    }),
  );
  type("Rating now", "900");
  type("Goal rating", "1700");
  click("Save goal");

  const replaced = await screen.findByText(
    /^Saved the chess.com Rapid goal: 1512/,
  );
  expect(replaced.textContent).toBe(
    "Saved the chess.com Rapid goal: 1512 to 1700. Your chess.com rating is synced, so we used 1512 instead of 900.",
  );
});
