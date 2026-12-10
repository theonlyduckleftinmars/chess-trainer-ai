import { fireEvent, screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { aGame, page } from "@/test/fakeServer";
import { gamesBackend, openGames } from "@/test/gamesServer";
import { click } from "@/test/helpers";

const najdorf = {
  eco: "B90",
  name: "Sicilian Defense: Najdorf Variation",
};

function asked(server: ReturnType<typeof gamesBackend>) {
  return server.calls
    .filter((call) => call.key === "GET /games")
    .map((call) => Object.fromEntries(call.url.searchParams));
}

test("the filter in the address goes to the API, and the page names it from the games it got", async () => {
  const server = gamesBackend({
    "GET /games": () => page([aGame({ opening: najdorf })]),
  });
  const address =
    "/games?opening=Sicilian%20Defense&color=white&site=chesscom&time_class=rapid";
  await openGames(address);

  expect(asked(server)).toEqual([
    {
      opening: "Sicilian Defense",
      color: "white",
      site: "chesscom",
      time_class: "rapid",
    },
  ]);
  expect(
    screen.getByText(
      "Filtered by: Sicilian Defense, playing White, chess.com, Rapid",
    ),
  ).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Show all games" }).getAttribute("href"),
  ).toBe("/games");
});

test("an opening in the address that the games don't carry is never shown", async () => {
  gamesBackend({ "GET /games": () => page([aGame({ opening: najdorf })]) });
  await openGames("/games?opening=Made%20Up%20Gambit");

  expect(screen.getByText("Filtered by: Sicilian Defense")).toBeDefined();
  expect(document.body.textContent).not.toContain("Made Up Gambit");
});

test("a filter with no games says so without repeating the address", async () => {
  gamesBackend({ "GET /games": () => page([]) });
  await openGames("/games?opening=Made%20Up%20Gambit&color=black");

  expect(screen.getByText("No games match this filter.")).toBeDefined();
  expect(screen.queryByText("No games yet.")).toBeNull();
  expect(document.body.textContent).not.toContain("Made Up Gambit");
  expect(screen.getByRole("link", { name: "Show all games" })).toBeDefined();
});

test.each([
  "/games?color=purple",
  "/games?site=somewhere",
  "/games?time_class=hyperbullet",
  "/games?opening=",
  `/games?opening=${"x".repeat(121)}`,
  "/games?opening=%00bad",
  "/games?opening=5",
])(
  "a filter that fails its check, %s, is dropped before the API is asked",
  async (address) => {
    const server = gamesBackend({ "GET /games": () => page([aGame()]) });
    await openGames(address);

    expect(asked(server)).toEqual([{}]);
    expect(screen.queryByText(/^Filtered by/)).toBeNull();
  },
);

test("showing more keeps the filter", async () => {
  const server = gamesBackend({
    "GET /games": (call) =>
      call.url.searchParams.has("cursor")
        ? page([aGame({ opening: najdorf })])
        : page([aGame({ opening: najdorf })], "next"),
  });
  await openGames("/games?color=white");

  click("Show more");
  await screen.findAllByText(najdorf.name);

  expect(asked(server)).toEqual([
    { color: "white" },
    { color: "white", cursor: "next" },
  ]);
});

const queensGambit = { eco: "D20", name: "Queen's Gambit Accepted" };
const vantKruijs = { eco: "A00", name: "Van't Kruijs Opening" };

test.each([
  ["/games?color=white", "Filtered by: playing White"],
  ["/games?site=lichess&time_class=blitz", "Filtered by: Lichess, Blitz"],
  ["/games?opening=%00bad&color=black", "Filtered by: playing Black"],
])(
  "the filter line for %s names only what the address filters by",
  async (address, line) => {
    gamesBackend({
      "GET /games": () =>
        page([
          aGame({ opening: queensGambit }),
          aGame({ opening: vantKruijs }),
        ]),
    });
    await openGames(address);

    expect(screen.getByText(/^Filtered by/).firstChild?.textContent).toBe(line);
  },
);

test("the unfiltered list shows no filter line", async () => {
  gamesBackend({ "GET /games": () => page([aGame()]) });
  await openGames();

  expect(screen.queryByText(/^Filtered by/)).toBeNull();
  expect(screen.queryByRole("link", { name: "Show all games" })).toBeNull();
});

test("Show all games by keyboard leaves the focus on the page heading", async () => {
  gamesBackend({ "GET /games": () => page([aGame({ opening: najdorf })]) });
  await openGames("/games?color=white");
  const link = screen.getByRole("link", { name: "Show all games" });
  link.focus();

  fireEvent.click(link);

  await waitFor(() =>
    expect(screen.queryByRole("link", { name: "Show all games" })).toBeNull(),
  );
  expect(document.activeElement).toBe(
    screen.getByRole("heading", { level: 1, name: "Your games" }),
  );
});

test("Show all games clears the filter", async () => {
  const server = gamesBackend({
    "GET /games": () => page([aGame({ opening: najdorf })]),
  });
  const router = await openGames("/games?color=white");

  fireEvent.click(screen.getByRole("link", { name: "Show all games" }));

  await screen.findByRole("heading", { level: 1, name: "Your games" });
  await waitFor(() => expect(asked(server).at(-1)).toEqual({}));
  expect(router.state.location.search).toEqual({});
});
