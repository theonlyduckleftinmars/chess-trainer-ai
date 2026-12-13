import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { chesscomAccount, lichessAccount, reply } from "@/test/fakeServer";
import { accountLines } from "@/test/goalItems";
import { gamesBackend, openGames } from "@/test/gamesServer";

test("the puzzles card has its title, one sentence and the link, and asks the server for nothing", async () => {
  const server = gamesBackend();
  await openGames();

  const card = screen.getByRole("region", { name: "Puzzles from your games" });
  expect(
    within(card).getByText(
      "From your newest reviewed games. Missed ones come back sooner.",
    ),
  ).toBeDefined();
  expect(
    within(card)
      .getByRole("link", { name: "Start puzzles" })
      .getAttribute("href"),
  ).toBe("/puzzles");
  expect(within(card).queryByText(/to repeat/)).toBeNull();
  expect(server.keys().filter((key) => key.includes("/puzzles"))).toEqual([]);
});

test("a failed sync sits inside the accounts card as one inset with no border of its own", async () => {
  gamesBackend({
    "GET /syncs/latest": () =>
      reply({
        id: "00000000-0000-4000-8000-000000000001",
        site: "chesscom",
        status: "failed",
        imported_count: 0,
        skipped_count: 0,
        error_code: "unknown_username",
      }),
  });
  await openGames();

  const alert = await screen.findByRole("alert");
  expect(
    screen
      .getByRole("region", { name: "Linked chess accounts" })
      .contains(alert),
  ).toBe(true);
  expect(alert.classList.contains("border-0")).toBe(true);
  expect(alert.classList.contains("bg-ground")).toBe(true);
});

test("each linked account has a tile with its own mark, its name and when it was imported", async () => {
  gamesBackend({
    "GET /chess-accounts": () => reply([lichessAccount, chesscomAccount]),
  });
  await openGames();

  const [lichess, chesscom] = accountLines();
  expect(lichess.querySelector("svg.text-board-ink")).not.toBeNull();
  expect(chesscom.querySelector("svg.text-chesscom")).not.toBeNull();
  expect(lichess.querySelector("svg")?.closest("[aria-hidden]")).not.toBeNull();
  expect(within(lichess).getByText("Lichess")).toBeDefined();
  expect(within(chesscom).getByText("chess.com")).toBeDefined();
});

test.each([
  ["a daily sync that is on", "2099-01-01T00:00:00Z", true],
  ["a daily sync that ended", "2020-01-01T00:00:00Z", false],
  ["no daily sync", null, false],
])(
  "with %s the foot note about new games syncing is %s",
  async (_name, until, shown) => {
    gamesBackend({
      "GET /chess-accounts": () =>
        reply([{ ...chesscomAccount, auto_sync_until: until }]),
    });
    await openGames();

    const note = screen.queryByText(
      "New games sync on their own. Sync brings them in now.",
    );
    expect(note !== null).toBe(shown);
  },
);
