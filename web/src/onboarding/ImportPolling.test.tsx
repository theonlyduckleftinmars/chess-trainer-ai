import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { focusManager } from "@tanstack/react-query";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import {
  aSync,
  chesscomAccount,
  failure,
  fakeServer,
  reply,
} from "@/test/fakeServer";
import { click, renderAt, session } from "@/test/helpers";

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
});

function server(latest: () => Response) {
  return fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": latest,
    "POST /syncs": () => reply(aSync(), 202),
  });
}

function polls(s: ReturnType<typeof server>) {
  return s.count("GET /syncs/latest");
}

async function open() {
  await renderAt("/welcome", session);
  await waitFor(() => expect(screen.queryByText("Loading...")).toBeNull());
}

function advance(ms: number) {
  return act(() => vi.advanceTimersByTimeAsync(ms));
}

function announcement() {
  return screen
    .getAllByRole("status")
    .map((node) => node.textContent)
    .join("|");
}

test("polls every 3 seconds while the import runs and stops when it is done", async () => {
  let imported = 0;
  const s = server(() =>
    reply(
      aSync(
        imported >= 9
          ? { status: "done", imported_count: imported }
          : { status: "running", imported_count: imported },
      ),
    ),
  );
  await open();
  await screen.findByText(
    "Importing rook_roller's games from chess.com: 0 games so far.",
  );
  expect(polls(s)).toBe(1);

  imported = 3;
  await advance(3000);
  expect(polls(s)).toBe(2);
  await screen.findByText(
    "Importing rook_roller's games from chess.com: 3 games so far.",
  );
  imported = 9;
  await advance(3000);
  await screen.findByText("Imported 9 games from rook_roller on chess.com.");
  expect(polls(s)).toBe(3);

  await advance(30_000);
  expect(polls(s)).toBe(3);
});

test("does not poll a sync that is already finished or failed", async () => {
  const s = server(() =>
    reply(aSync({ status: "failed", error_code: "site_busy" })),
  );
  await open();
  await screen.findByRole("alert");

  await advance(30_000);

  expect(polls(s)).toBe(1);
});

test("announces the start and the end of the import, not every poll", async () => {
  let imported = 0;
  server(() =>
    reply(
      aSync(
        imported >= 9
          ? { status: "done", imported_count: imported }
          : { status: "running", imported_count: imported },
      ),
    ),
  );
  await open();
  await screen.findByText(
    "Importing rook_roller's games from chess.com: 0 games so far.",
  );
  const readings = [announcement()];

  for (const count of [3, 5, 7]) {
    imported = count;
    await advance(3000);
    await screen.findByText(
      `Importing rook_roller's games from chess.com: ${count} games so far.`,
    );
    readings.push(announcement());
  }
  imported = 9;
  await advance(3000);
  await screen.findByText("Imported 9 games from rook_roller on chess.com.");
  readings.push(announcement());

  expect(readings).toEqual([
    "Importing your games.",
    "Importing your games.",
    "Importing your games.",
    "Importing your games.",
    "Import finished: 9 games imported.",
  ]);
  const visible = screen.getByText(
    "Imported 9 games from rook_roller on chess.com.",
  );
  expect(
    visible.closest("[aria-live], [role=status], [role=alert]"),
  ).toBeNull();
});

test("pauses in a hidden tab and fetches once when the tab is shown again", async () => {
  const s = server(() => reply(aSync({ status: "running" })));
  await open();
  await screen.findByText(
    "Importing rook_roller's games from chess.com: 0 games so far.",
  );
  expect(polls(s)).toBe(1);

  act(() => focusManager.setFocused(false));
  await advance(15_000);
  expect(polls(s)).toBe(1);

  act(() => focusManager.setFocused(true));
  await waitFor(() => expect(polls(s)).toBe(2));
  await advance(100);
  expect(polls(s)).toBe(2);
  await advance(3000);
  expect(polls(s)).toBe(3);
});

test("gives up after three failed polls in a row and polls again after Try again", async () => {
  let up = true;
  const s = server(() =>
    up
      ? reply(aSync({ status: "running", imported_count: 2 }))
      : failure(503, "service_unavailable", "req-poll"),
  );
  await open();
  await screen.findByText(
    "Importing rook_roller's games from chess.com: 2 games so far.",
  );
  up = false;

  await advance(3000);
  await advance(3000);
  expect(screen.queryByRole("alert")).toBeNull();
  await advance(3000);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The service is unavailable.");
  expect(alert.textContent).toContain("Request ID: req-poll");
  const attempts = polls(s);
  expect(attempts).toBe(4);

  await advance(30_000);
  expect(polls(s)).toBe(attempts);

  up = true;
  click("Try again");
  await screen.findByText(
    "Importing rook_roller's games from chess.com: 2 games so far.",
  );
  await advance(3000);
  expect(polls(s)).toBe(attempts + 2);
});

test("a poll that fails once and then works does not count against the three", async () => {
  let calls = 0;
  const s = server(() => {
    calls += 1;
    return calls === 2 || calls === 3
      ? failure(503, "service_unavailable")
      : reply(aSync({ status: "running", imported_count: calls }));
  });
  await open();
  await screen.findByText(
    "Importing rook_roller's games from chess.com: 1 games so far.".replace(
      "1 games",
      "1 game",
    ),
  );

  await advance(3000);
  await advance(3000);
  await advance(3000);

  await screen.findByText(
    "Importing rook_roller's games from chess.com: 4 games so far.",
  );
  expect(screen.queryByRole("alert")).toBeNull();
  expect(polls(s)).toBe(4);
});

test("a first load that keeps failing shows the failure after three tries", async () => {
  let up = false;
  const s = fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () =>
      up
        ? reply(aSync({ status: "done", imported_count: 3 }))
        : failure(503, "service_unavailable", "req-first"),
  });
  await open();
  await screen.findByText("Checking your import...");

  await advance(6000);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-first");
  expect(polls(s)).toBe(3);
  up = true;
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await screen.findByText("Imported 3 games from rook_roller on chess.com.");
});
