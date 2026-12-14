import { focusManager } from "@tanstack/react-query";
import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import {
  aGame,
  aSync,
  chesscomAccount,
  failure,
  fakeServer,
  page,
  reply,
} from "@/test/fakeServer";
import { renderAt, session, type } from "@/test/helpers";

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
});

const day = (n: number) => `2026-12-${String(n).padStart(2, "0")}T12:00:00Z`;

function played(
  timeClass: string,
  rating: number,
  n: number,
  site = "chesscom",
) {
  return aGame({
    time_class: timeClass,
    user_rating: rating,
    played_at: day(n),
    site,
  });
}

const blitzPlayer = () => [
  played("rapid", 880, 9),
  played("blitz", 700, 8),
  played("blitz", 690, 7),
  played("blitz", 650, 6),
];

function backend(
  games: () => Response,
  sync: () => Response = () => reply(aSync({ status: "done" })),
) {
  return fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": sync,
    "GET /games": games,
  });
}

async function openStepTwo() {
  await renderAt("/welcome", session);
  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });
}

function timeControl() {
  return (screen.getByLabelText("Time control") as HTMLSelectElement).value;
}

function rating() {
  return (screen.getByLabelText("Rating now") as HTMLInputElement).value;
}

function advance(ms: number) {
  return act(() => vi.advanceTimersByTimeAsync(ms));
}

test("starts as the time control with the most games among the newest 20 and the newest rating for it", async () => {
  backend(() => page(blitzPlayer()));
  await openStepTwo();

  await waitFor(() => expect(timeControl()).toBe("blitz"));
  expect(rating()).toBe("700");
  expect((screen.getByLabelText("Site") as HTMLSelectElement).value).toBe(
    "chesscom",
  );
});

test("counts the newest 20 games only, and reads page 1 only", async () => {
  const server = fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () => reply(aSync({ status: "done" })),
    "GET /games": () => page(blitzPlayer(), { total: 45 }),
  });
  await openStepTwo();

  await waitFor(() => expect(timeControl()).toBe("blitz"));
  const pages = server.calls
    .filter((call) => call.key === "GET /games")
    .map((call) => call.url.searchParams.get("page"));
  expect(pages.length).toBeGreaterThan(0);
  expect(pages.every((asked) => asked === "1")).toBe(true);
  const limits = server.calls
    .filter((call) => call.key === "GET /games")
    .map((call) => call.url.searchParams.get("limit"));
  expect(limits.every((asked) => asked === "20")).toBe(true);
});

test("starts as Rapid with no rating when no game has arrived", async () => {
  const server = backend(() => page([]));
  await openStepTwo();
  await waitFor(() => expect(server.count("GET /games")).toBeGreaterThan(0));

  expect(timeControl()).toBe("rapid");
  expect(rating()).toBe("");
});

test("ignores games from the other site", async () => {
  backend(() => page([played("blitz", 1500, 9, "lichess")]));
  await openStepTwo();
  await advance(100);

  expect(timeControl()).toBe("rapid");
  expect(rating()).toBe("");
});

test("follows the import: the games that arrive later fill in the form", async () => {
  let games: unknown[] = [];
  let imported = 0;
  const server = backend(
    () => page(games),
    () => reply(aSync({ status: "running", imported_count: imported })),
  );
  await openStepTwo();
  await waitFor(() => expect(server.count("GET /games")).toBeGreaterThan(0));
  expect(timeControl()).toBe("rapid");

  games = blitzPlayer();
  imported = 4;
  await advance(3000);

  await waitFor(() => expect(timeControl()).toBe("blitz"));
  expect(rating()).toBe("700");
});

test("reloads the games when the import moves, and not when a poll brings nothing new", async () => {
  let imported = 0;
  const server = backend(
    () => page([]),
    () => reply(aSync({ status: "running", imported_count: imported })),
  );
  await openStepTwo();
  await advance(100);
  const loaded = server.count("GET /games");

  await advance(3000);
  await advance(3000);
  expect(server.count("GET /games")).toBe(loaded);
  imported = 2;
  await advance(3000);

  await waitFor(() => expect(server.count("GET /games")).toBe(loaded + 1));
  await advance(3000);
  expect(server.count("GET /games")).toBe(loaded + 1);
});

test("never overwrites a rating the user typed", async () => {
  let games: unknown[] = [];
  const server = backend(
    () => page(games),
    () => reply(aSync({ status: "running", imported_count: 0 })),
  );
  await openStepTwo();
  await waitFor(() => expect(server.count("GET /games")).toBeGreaterThan(0));
  type("Rating now", "777");

  games = blitzPlayer();
  focusManager.setFocused(false);
  act(() => focusManager.setFocused(true));
  await waitFor(() => expect(timeControl()).toBe("blitz"));

  expect(rating()).toBe("777");
});

test("never overwrites a time control the user changed, and the rating follows that choice", async () => {
  let games: unknown[] = [];
  const server = backend(() => page(games));
  await openStepTwo();
  await waitFor(() => expect(server.count("GET /games")).toBeGreaterThan(0));
  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "rapid" },
  });
  fireEvent.blur(screen.getByLabelText("Time control"));

  games = blitzPlayer();
  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));
  await waitFor(() => expect(server.count("GET /games")).toBe(2));

  expect(timeControl()).toBe("rapid");
  await waitFor(() => expect(rating()).toBe("880"));
});

test("never overwrites a time control the user picked that is also the starting one", async () => {
  let games: unknown[] = [];
  const server = backend(() => page(games));
  await openStepTwo();
  await waitFor(() => expect(server.count("GET /games")).toBeGreaterThan(0));
  const select = screen.getByLabelText("Time control");
  fireEvent.focus(select);
  fireEvent.blur(select);

  games = blitzPlayer();
  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));
  await waitFor(() => expect(server.count("GET /games")).toBe(2));

  expect(timeControl()).toBe("rapid");
  await waitFor(() => expect(rating()).toBe("880"));
});

test("changing the time control brings the newest rating for it, or clears one that no longer fits", async () => {
  backend(() => page(blitzPlayer()));
  await openStepTwo();
  await waitFor(() => expect(rating()).toBe("700"));

  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "rapid" },
  });
  await waitFor(() => expect(rating()).toBe("880"));
  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "classical" },
  });

  await waitFor(() => expect(rating()).toBe(""));
});

test("changing the time control leaves a rating the user typed", async () => {
  backend(() => page(blitzPlayer()));
  await openStepTwo();
  await waitFor(() => expect(rating()).toBe("700"));
  type("Rating now", "712");

  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "rapid" },
  });

  await advance(100);
  expect(rating()).toBe("712");
});

test("the form saves the values it was filled with", async () => {
  const server = fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () => reply(aSync({ status: "done" })),
    "GET /games": () => page(blitzPlayer()),
    "PUT /goals/chesscom/blitz": () =>
      reply({
        site: "chesscom",
        time_class: "blitz",
        current_rating: 700,
        goal_rating: 900,
      }),
  });
  await openStepTwo();
  await waitFor(() => expect(rating()).toBe("700"));
  type("Goal rating", "900");

  fireEvent.click(
    screen.getByRole("button", { name: "Save and see my games" }),
  );

  await waitFor(() =>
    expect(server.keys()).toContain("PUT /goals/chesscom/blitz"),
  );
  expect(
    server.calls.find((call) => call.key === "PUT /goals/chesscom/blitz")?.body,
  ).toEqual({ current_rating: 700, goal_rating: 900 });
});

test("skipping step 1 asks for no games and starts as Rapid with no rating", async () => {
  const server = fakeServer({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });
  await renderAt("/welcome", session);
  await screen.findByRole("heading", { name: "Step 1 of 3: Link your games" });
  fireEvent.click(screen.getByRole("button", { name: "Skip for now" }));
  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });

  await advance(100);

  expect(server.keys()).not.toContain("GET /games");
  expect(timeControl()).toBe("rapid");
  expect(rating()).toBe("");
});

test("games that cannot be loaded leave the form as it was, usable and without an alert", async () => {
  const server = backend(() => failure(503, "service_unavailable"));
  await openStepTwo();

  await advance(100);

  expect(server.keys()).toContain("GET /games");
  expect(timeControl()).toBe("rapid");
  expect(rating()).toBe("");
  expect(screen.queryByRole("alert")).toBeNull();
  type("Rating now", "850");
  expect(rating()).toBe("850");
});
