import { fireEvent, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import {
  aSync,
  chesscomAccount,
  lichessAccount,
  reply,
  unverifiedLichessAccount,
} from "@/test/fakeServer";
import { gamesBackend, openGames } from "@/test/gamesServer";
import { click, type } from "@/test/helpers";

test("an unverified Lichess account says to verify, links to Settings, and has no Sync button", async () => {
  const server = gamesBackend({
    "GET /chess-accounts": () => reply([unverifiedLichessAccount]),
  });
  await openGames();

  const link = screen.getByRole("link", { name: "Verify Lichess" });
  expect(link.getAttribute("href")).toBe("/settings");
  expect(link.className).toContain("h-11");
  expect(screen.queryByRole("button", { name: /^Sync/ })).toBeNull();
  expect(screen.getByText("Not imported yet")).toBeDefined();
  expect(screen.getByText("Not verified, so syncing is paused.")).toBeDefined();
  expect(server.count("POST /syncs")).toBe(0);
});

test("a verified Lichess account keeps its Sync button and offers no link to verify", async () => {
  gamesBackend({ "GET /chess-accounts": () => reply([lichessAccount]) });
  await openGames();

  expect(screen.getByRole("button", { name: "Sync Lichess" })).toBeDefined();
  expect(screen.queryByRole("link", { name: /^Verify/ })).toBeNull();
});

test("only the Lichess line asks for verifying when both sites are linked", async () => {
  gamesBackend({
    "GET /chess-accounts": () =>
      reply([chesscomAccount, unverifiedLichessAccount]),
  });
  await openGames();

  const [chesscom, lichess] = within(
    screen.getByRole("region", { name: "Linked chess accounts" }),
  ).getAllByRole("listitem");
  expect(
    within(chesscom).getByRole("button", { name: "Sync chess.com" }),
  ).toBeDefined();
  expect(
    within(lichess).getByRole("link", { name: "Verify Lichess" }),
  ).toBeDefined();
  expect(within(lichess).queryByRole("button")).toBeNull();
});

test("a chess.com account that was never verified syncs as before", async () => {
  gamesBackend({
    "GET /chess-accounts": () => reply([{ ...chesscomAccount }]),
  });
  await openGames();

  expect(
    (
      screen.getByRole("button", {
        name: "Sync chess.com",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(false);
  expect(screen.queryByRole("link", { name: /^Verify/ })).toBeNull();
});

test("a failed sync of an unverified account offers no retry that cannot work", async () => {
  gamesBackend({
    "GET /chess-accounts": () => reply([unverifiedLichessAccount]),
    "GET /syncs/latest": () =>
      reply(
        aSync({
          site: "lichess",
          status: "failed",
          error_code: "account_not_verified",
        }),
      ),
  });
  await openGames();

  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("linking a new Lichess account from the list links it and starts no import", async () => {
  let linked: unknown[] = [];
  const server = gamesBackend({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/lichess": () => {
      linked = [unverifiedLichessAccount];
      return reply(unverifiedLichessAccount);
    },
    "POST /syncs": () => reply(aSync({ site: "lichess" }), 202),
  });
  await openGames();

  fireEvent.click(screen.getByRole("radio", { name: "Lichess" }));
  type("Username", "Rook_Roller");
  click("Link and import");

  await screen.findByRole("link", { name: "Verify Lichess" });
  expect(server.count("PUT /chess-accounts/lichess")).toBe(1);
  expect(server.count("POST /syncs")).toBe(0);
  expect(screen.queryByRole("alert")).toBeNull();
});

test("linking a Lichess account that is already verified starts the import", async () => {
  let linked: unknown[] = [];
  const server = gamesBackend({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/lichess": () => {
      linked = [lichessAccount];
      return reply(lichessAccount);
    },
    "POST /syncs": () => reply(aSync({ site: "lichess" }), 202),
  });
  await openGames();

  fireEvent.click(screen.getByRole("radio", { name: "Lichess" }));
  type("Username", "Rook_Roller");
  click("Link and import");

  await screen.findByText("Waiting to start.");
  expect(server.count("POST /syncs")).toBe(1);
});

test("a sync the API refuses as not verified says so in words and links to Settings", async () => {
  let verified = true;
  gamesBackend({
    "GET /chess-accounts": () =>
      reply([verified ? lichessAccount : unverifiedLichessAccount]),
    "POST /syncs": () => {
      verified = false;
      return new Response(
        JSON.stringify({
          success: false,
          data: null,
          error: {
            code: "account_not_verified",
            message: "The server says no",
            request_id: "req-1",
          },
        }),
        { status: 409, headers: { "Content-Type": "application/json" } },
      );
    },
  });
  await openGames();

  click("Sync Lichess");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "Verify your Lichess account in Settings before you sync it.",
  );
  expect(alert.textContent).not.toContain("The server says");
  await screen.findByRole("link", { name: "Verify Lichess" });
});

test("a failed sync that says the account was not verified gives our words and a retry once it is verified", async () => {
  gamesBackend({
    "GET /chess-accounts": () => reply([lichessAccount]),
    "GET /syncs/latest": () =>
      reply(
        aSync({
          site: "lichess",
          status: "failed",
          error_code: "account_not_verified",
        }),
      ),
  });
  await openGames();

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "Verify your Lichess account in Settings before you sync it.",
  );
  expect(alert.textContent).not.toContain("account_not_verified");
  expect(screen.getByRole("button", { name: "Try again" })).toBeDefined();
});
