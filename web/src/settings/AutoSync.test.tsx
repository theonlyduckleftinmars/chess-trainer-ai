import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import {
  chesscomAccount,
  failure,
  fakeServer,
  lichessAccount,
  reply,
} from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";

type Handlers = Parameters<typeof fakeServer>[0];

const NOW = new Date("2026-12-10T12:00:00Z");
const ON_UNTIL = "2027-01-09T12:00:00Z";
const ENDED_ON = "2026-12-09T12:00:00Z";
const CHESSCOM = "Sync new games once a day on chess.com";
const LICHESS = "Sync new games once a day on Lichess";

const linked = (until: string | null) => ({
  ...chesscomAccount,
  auto_sync_until: until,
});

async function openSettings(handlers: Handlers = {}) {
  vi.useFakeTimers({ toFake: ["Date"], now: NOW });
  const server = fakeServer({
    "GET /chess-accounts": () => reply([linked(null)]),
    "GET /goals": () => reply([]),
    ...handlers,
  });
  await renderAt("/settings", session);
  await waitFor(() => expect(screen.queryByText("Loading...")).toBeNull());
  return server;
}

function box(name: string) {
  return screen.getByRole("checkbox", { name }) as HTMLInputElement;
}

function statusLine(name = CHESSCOM) {
  const id = box(name).getAttribute("aria-describedby") ?? "";
  const detail = document.getElementById(id) as HTMLElement;
  return within(detail).getByRole("status");
}

afterEach(() => vi.useRealTimers());

test("an account that was never switched on has an empty box and says what it would do", async () => {
  await openSettings();

  const checkbox = box(CHESSCOM);
  expect(checkbox.checked).toBe(false);
  const detail = document.getElementById(
    checkbox.getAttribute("aria-describedby") ?? "",
  );
  expect(detail?.textContent).toBe(
    "Once a day we ask chess.com for new games from rook_roller and review up to 10 of them, inside your daily review limit.",
  );
  expect(within(detail as HTMLElement).queryByRole("status")?.textContent).toBe(
    "",
  );
  expect(screen.queryByText(/On until/)).toBeNull();
  expect(screen.queryByText(/Ended on/)).toBeNull();
});

test("the label is the visible words and the site is in the accessible name", async () => {
  await openSettings();

  const label = box(CHESSCOM).closest("label");
  expect(label?.textContent).toBe("Sync new games once a day");
});

test("an account that is on shows the box checked and the day it ends", async () => {
  await openSettings({
    "GET /chess-accounts": () => reply([linked(ON_UNTIL)]),
  });

  expect(box(CHESSCOM).checked).toBe(true);
  expect(statusLine().textContent).toBe("On until Jan 9, 2027");
});

test("a date in this year has no year", async () => {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-01T12:00:00Z") });
  await openSettings({
    "GET /chess-accounts": () => reply([linked("2026-12-31T12:00:00Z")]),
  });

  expect(statusLine().textContent).toBe("On until Dec 31");
});

test("an account whose time ran out shows the box empty and the day it ended", async () => {
  await openSettings({
    "GET /chess-accounts": () => reply([linked(ENDED_ON)]),
  });

  expect(box(CHESSCOM).checked).toBe(false);
  expect(statusLine().textContent).toBe("Ended on Dec 9");
});

test("an answer without the field is read as off", async () => {
  await openSettings({
    "GET /chess-accounts": () => reply([{ ...chesscomAccount }]),
  });

  expect(box(CHESSCOM).checked).toBe(false);
});

test("a site that is not linked has no box", async () => {
  await openSettings();

  expect(screen.queryByRole("checkbox", { name: LICHESS })).toBeNull();
  expect(
    screen.getAllByRole("checkbox", { name: /^Sync new games once a day/ }),
  ).toHaveLength(1);
});

test("switching it on sends on: true, shows it saving, then shows the new end date", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let until: string | null = null;
  const server = await openSettings({
    "GET /chess-accounts": () => reply([linked(until)]),
    "PUT /chess-accounts/chesscom/auto-sync": async () => {
      await held;
      until = ON_UNTIL;
      return reply(linked(until));
    },
  });

  fireEvent.click(box(CHESSCOM));

  await waitFor(() => expect(statusLine().textContent).toBe("Saving..."));
  expect(box(CHESSCOM).checked).toBe(true);
  release();
  await waitFor(() =>
    expect(statusLine().textContent).toBe("On until Jan 9, 2027"),
  );
  expect(box(CHESSCOM).checked).toBe(true);
  expect(
    server.calls.find((c) => c.key === "PUT /chess-accounts/chesscom/auto-sync")
      ?.body,
  ).toEqual({ on: true });
  expect(server.count("GET /chess-accounts")).toBe(2);
});

test("switching it off sends on: false and clears the date", async () => {
  let until: string | null = ON_UNTIL;
  const server = await openSettings({
    "GET /chess-accounts": () => reply([linked(until)]),
    "PUT /chess-accounts/chesscom/auto-sync": () => {
      until = null;
      return reply(linked(null));
    },
  });

  fireEvent.click(box(CHESSCOM));

  await waitFor(() => expect(box(CHESSCOM).checked).toBe(false));
  await waitFor(() => expect(statusLine().textContent).toBe(""));
  expect(
    server.calls.find((c) => c.key === "PUT /chess-accounts/chesscom/auto-sync")
      ?.body,
  ).toEqual({ on: false });
});

test("a lapsed account is switched on again by checking the box", async () => {
  let until: string | null = ENDED_ON;
  const server = await openSettings({
    "GET /chess-accounts": () => reply([linked(until)]),
    "PUT /chess-accounts/chesscom/auto-sync": () => {
      until = ON_UNTIL;
      return reply(linked(until));
    },
  });

  fireEvent.click(box(CHESSCOM));

  await waitFor(() =>
    expect(statusLine().textContent).toBe("On until Jan 9, 2027"),
  );
  expect(
    server.calls.find((c) => c.key === "PUT /chess-accounts/chesscom/auto-sync")
      ?.body,
  ).toEqual({ on: true });
});

test("a second click while one is being saved sends nothing more", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const server = await openSettings({
    "PUT /chess-accounts/chesscom/auto-sync": async () => {
      await held;
      return reply(linked(ON_UNTIL));
    },
  });

  fireEvent.click(box(CHESSCOM));
  fireEvent.click(box(CHESSCOM));
  release();

  await waitFor(() =>
    expect(server.count("PUT /chess-accounts/chesscom/auto-sync")).toBe(1),
  );
});

test.each([
  [404, "not_found", "That was already removed. Reload the page."],
  [429, "rate_limited", "Too many requests."],
  [503, "service_unavailable", "The service is unavailable."],
])(
  "a refusal with %i %s shows its message and the request ID and puts the box back",
  async (status, code, text) => {
    await openSettings({
      "PUT /chess-accounts/chesscom/auto-sync": () =>
        failure(status, code, "req-auto"),
    });

    fireEvent.click(box(CHESSCOM));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-auto");
    await waitFor(() => expect(box(CHESSCOM).checked).toBe(false));
    expect(statusLine().textContent).toBe("");
  },
);

test("a box can be tried again after a refusal, and the notice goes away", async () => {
  let up = false;
  await openSettings({
    "PUT /chess-accounts/chesscom/auto-sync": () =>
      up ? reply(linked(ON_UNTIL)) : failure(503, "service_unavailable"),
    "GET /chess-accounts": () => reply([linked(up ? ON_UNTIL : null)]),
  });
  fireEvent.click(box(CHESSCOM));
  await screen.findByRole("alert");
  up = true;

  fireEvent.click(box(CHESSCOM));

  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  await waitFor(() => expect(box(CHESSCOM).checked).toBe(true));
});

test("each linked account has its own box and a change reaches only its site", async () => {
  const server = await openSettings({
    "GET /chess-accounts": () =>
      reply([linked(ON_UNTIL), { ...lichessAccount, auto_sync_until: null }]),
    "PUT /chess-accounts/lichess/auto-sync": () =>
      reply({ ...lichessAccount, auto_sync_until: ON_UNTIL }),
  });

  expect(box(CHESSCOM).checked).toBe(true);
  expect(box(LICHESS).checked).toBe(false);
  fireEvent.click(box(LICHESS));

  await waitFor(() =>
    expect(server.keys()).toContain("PUT /chess-accounts/lichess/auto-sync"),
  );
  expect(server.keys()).not.toContain("PUT /chess-accounts/chesscom/auto-sync");
});

test("the keyboard reaches the box between the account line and the next field", async () => {
  await openSettings();

  const unlink = screen.getByRole("button", { name: "Unlink chess.com" });
  const checkbox = box(CHESSCOM);

  expect(
    unlink.compareDocumentPosition(checkbox) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(checkbox.tabIndex).toBe(0);
  expect(checkbox.disabled).toBe(false);
});
