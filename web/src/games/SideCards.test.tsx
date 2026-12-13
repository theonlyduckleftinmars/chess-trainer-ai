import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import {
  chesscomAccount,
  failure,
  lichessAccount,
  reply,
} from "@/test/fakeServer";
import { accountLines } from "@/test/goalItems";
import { gamesBackend, noPuzzles, openGames } from "@/test/gamesServer";
import { lineText } from "@/test/lineText";

const batch = (overrides: Record<string, unknown>) => ({
  ...noPuzzles,
  ...overrides,
});

function puzzlesCard() {
  return screen.getByRole("region", { name: "Puzzles from your games" });
}

test("the puzzles card counts the repeats and the new ones, and says where they come from", async () => {
  gamesBackend({
    "GET /puzzles": () => reply(batch({ due: 2, new: 3, games: 8 })),
  });
  await openGames();

  const card = await screen.findByRole("region", {
    name: "Puzzles from your games",
  });
  await within(card).findByText(lineText("2 to repeat, 3 new"));
  expect(
    within(card).getByText(
      "From your 8 newest reviewed games. Missed ones come back sooner.",
    ),
  ).toBeDefined();
  expect(
    within(card)
      .getByRole("link", { name: "Start puzzles" })
      .getAttribute("href"),
  ).toBe("/puzzles");
});

test("one reviewed game is named in the singular", async () => {
  gamesBackend({
    "GET /puzzles": () => reply(batch({ due: 0, new: 1, games: 1 })),
  });
  await openGames();

  expect(
    await within(puzzlesCard()).findByText(
      "From your newest reviewed game. Missed ones come back sooner.",
    ),
  ).toBeDefined();
});

test.each([
  ["no reviewed game yet", () => reply(batch({ games: 0 }))],
  ["a failed answer", () => failure(503, "service_unavailable")],
])("with %s the puzzles card keeps only its link", async (_name, answer) => {
  const server = gamesBackend({ "GET /puzzles": answer });
  await openGames();

  await within(puzzlesCard()).findByRole("link", { name: "Start puzzles" });
  expect(server.keys()).toContain("GET /puzzles");
  expect(within(puzzlesCard()).queryByText(/to repeat/)).toBeNull();
  expect(within(puzzlesCard()).queryByText(/newest reviewed/)).toBeNull();
  expect(screen.queryByRole("alert")).toBeNull();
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
  expect(lichess.querySelector('svg[data-site="lichess"]')).not.toBeNull();
  expect(chesscom.querySelector('svg[data-site="chesscom"]')).not.toBeNull();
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
