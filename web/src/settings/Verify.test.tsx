import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { leaveTo } from "@/lib/leave";
import {
  chesscomAccount,
  failure,
  fakeServer,
  lichessAccount,
  reply,
  unverifiedLichessAccount,
} from "@/test/fakeServer";
import { click, renderAt, session } from "@/test/helpers";

vi.mock("@/lib/leave", () => ({ leaveTo: vi.fn() }));

const START = "POST /chess-accounts/lichess/verify/start";
const AUTHORIZE =
  "https://lichess.org/oauth?response_type=code&client_id=chess-coach&state=abc";

async function openSettings(
  accounts: unknown[],
  handlers: Parameters<typeof fakeServer>[0] = {},
) {
  const server = fakeServer({
    "GET /chess-accounts": () => reply(accounts),
    "GET /goals": () => reply([]),
    ...handlers,
  });
  await renderAt("/settings", session);
  await waitFor(() => expect(screen.queryByText("Loading...")).toBeNull());
  return server;
}

function lichessRow() {
  const row = screen.getByText("Lichess:").closest("li");
  if (!row) throw new Error("no Lichess row");
  return row;
}

test("an unverified Lichess account says syncing is paused and offers a Verify button", async () => {
  await openSettings([unverifiedLichessAccount]);

  const row = within(lichessRow());
  expect(row.getByText("Not verified, so syncing is paused.")).toBeDefined();
  expect(row.queryByText("Verified")).toBeNull();
  const button = row.getByRole("button", { name: "Verify with Lichess" });
  expect(button.className).toContain("min-h-11");
});

test("a verified Lichess account says Verified and offers no button", async () => {
  await openSettings([lichessAccount]);

  const row = within(lichessRow());
  expect(row.getByText("Verified")).toBeDefined();
  expect(row.queryByText(/Not verified/)).toBeNull();
  expect(row.queryByRole("button", { name: /Verify/ })).toBeNull();
});

test("a chess.com account shows no verification at all", async () => {
  await openSettings([chesscomAccount]);

  expect(screen.queryByText("Verified")).toBeNull();
  expect(screen.queryByText(/Not verified/)).toBeNull();
  expect(screen.queryByRole("button", { name: /Verify/ })).toBeNull();
});

test("a Lichess account the API sends with no verified_at counts as not verified", async () => {
  await openSettings([
    { site: "lichess", username: "rook_roller", last_synced_at: null },
  ]);

  expect(screen.getByText("Not verified, so syncing is paused.")).toBeDefined();
});

test("Verify with Lichess asks the API once and goes to the address it answers", async () => {
  const server = await openSettings([unverifiedLichessAccount], {
    [START]: () => reply({ authorize_url: AUTHORIZE }),
  });

  const button = screen.getByRole("button", { name: "Verify with Lichess" });
  fireEvent.click(button);
  fireEvent.click(button);

  await waitFor(() => expect(leaveTo).toHaveBeenCalledWith(AUTHORIZE));
  expect(leaveTo).toHaveBeenCalledTimes(1);
  expect(server.count(START)).toBe(1);
  expect(server.calls.find((call) => call.key === START)?.body).toBeUndefined();
});

test.each([
  ["another site", "https://evil.example/oauth?state=abc"],
  ["Lichess with no query", "https://lichess.org/oauth"],
  ["a look-alike host", "https://lichess.org.evil.example/oauth?state=abc"],
  ["a user-info trick", "https://lichess.org@evil.example/oauth?state=abc"],
  ["plain http", "http://lichess.org/oauth?state=abc"],
  ["another Lichess path", "https://lichess.org/login?state=abc"],
  ["a script address", "javascript:alert(1)"],
])("an address on %s is never followed", async (_name, address) => {
  await openSettings([unverifiedLichessAccount], {
    [START]: () => reply({ authorize_url: address }),
  });

  click("Verify with Lichess");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Something went wrong");
  expect(leaveTo).not.toHaveBeenCalled();
});

test.each([
  [
    429,
    "verify_limit_reached",
    "You've tried to verify too many times this hour. Try again later.",
  ],
  [409, "account_not_linked", "Link an account for this site first."],
  [503, "site_busy", "The site is busy right now. Try again in a minute."],
  [503, "site_unavailable", "The site isn't answering. Try again later."],
])(
  "a %i %s answer says what to do and goes nowhere",
  async (status, code, words) => {
    await openSettings([unverifiedLichessAccount], {
      [START]: () => failure(status, code, "req-verify"),
    });

    click("Verify with Lichess");

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(words);
    expect(alert.textContent).toContain("Request ID: req-verify");
    expect(alert.textContent).not.toContain("The server says");
    expect(leaveTo).not.toHaveBeenCalled();
    expect(
      (
        screen.getByRole("button", {
          name: "Verify with Lichess",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false);
  },
);
