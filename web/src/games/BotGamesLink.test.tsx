import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { failure, reply } from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";
import { gamesBackend, openGames } from "@/test/gamesServer";

function expectLinkFirst() {
  const heading = screen.getByRole("heading", { level: 1 });
  const link = screen.getByRole("link", { name: "Watch bot games" });
  expect(link.getAttribute("href")).toBe("/bot-games");
  expect(heading.nextElementSibling).toBe(link);
}

test("the link to the bot games is first under the heading while the accounts load", async () => {
  gamesBackend({ "GET /chess-accounts": () => new Promise(() => {}) });
  await renderAt("/games", session);

  expect(screen.getByRole("status").textContent).toBe("Loading...");
  expectLinkFirst();
});

test("the link to the bot games is first under the heading when the accounts cannot load", async () => {
  gamesBackend({
    "GET /chess-accounts": () => failure(503, "service_unavailable"),
  });
  await openGames();

  await screen.findByRole("alert");
  expectLinkFirst();
});

test("the link to the bot games is first under the heading with no linked account", async () => {
  gamesBackend({ "GET /chess-accounts": () => reply([]) });
  await openGames();

  expect(screen.getByLabelText("Username")).toBeDefined();
  expectLinkFirst();
});

test("the link to the bot games is first under the heading with a linked account", async () => {
  gamesBackend();
  await openGames();

  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Sync chess.com" }),
    ).toBeDefined(),
  );
  expectLinkFirst();
});
